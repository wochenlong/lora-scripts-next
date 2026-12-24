"""Loopback transport shared by the command line and stdio adapter."""
import hashlib
import hmac
import http.client
import json as codec
import re
import secrets
from urllib.parse import urlencode

from mikazuki.instance_identity import INSTANCE_ID


class AgentError(Exception):
    def __init__(self, code: str, status: int = 0, detail: dict | None = None):
        self.code = code
        self.status = status
        self.detail = detail or {}
        super().__init__(code)


def parse_port(url):
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", url or "")
    if not match or int(match[1]) > 65535:
        raise AgentError("INVALID_LOCAL_URL")
    return int(match[1])


def proof(key, port, challenge):
    data = f"{INSTANCE_ID}:{port}:{challenge}".encode()
    return hmac.new(key.encode(), data, hashlib.sha256).hexdigest()


def _decode(response):
    data = response.read(16 * 1024 * 1024 + 1)
    if len(data) > 16 * 1024 * 1024 or response.getheader("Content-Type", "").split(";")[0] != "application/json":
        raise AgentError("UNEXPECTED_RESPONSE", response.status)
    try:
        value = codec.loads(data)
    except (ValueError, UnicodeError):
        raise AgentError("UNEXPECTED_RESPONSE", response.status) from None
    if not isinstance(value, dict):
        raise AgentError("UNEXPECTED_RESPONSE", response.status)
    if response.status != 200:
        detail = value.get("detail", {})
        key = detail.get("code") if isinstance(detail, dict) else detail
        code = key if isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_]{1,80}", key) else "HTTP_ERROR"
        safe = {k: v for k, v in detail.items() if k in {"field", "retryable", "allowed", "unsupported"}
                and isinstance(v, (str, bool, list))} if isinstance(detail, dict) else {}
        raise AgentError(code, response.status, safe)
    return value


class Client:
    def __init__(self, base_url: str, token: str):
        self.port = parse_port(base_url)
        self._token = token

    def capabilities(self):
        result = self.request("GET", "/api/agent/capabilities")
        if result.get("instance_id") != INSTANCE_ID or result.get("contract_version") != "1.0":
            raise AgentError("INSTANCE_MISMATCH")
        return result

    def probe(self):
        return self._exchange(None, None, None)

    def held(self, discard=None):
        from urllib.parse import urlencode
        from mikazuki.agent_service import read_registration
        if read_registration(self.port)["mode"] != "headless":
            raise AgentError("NOT_HEADLESS")
        query = "?" + urlencode({"discard": discard}) if discard else ""
        return self._exchange("POST", "/api/agent/held" + query, None, control=True)

    def stop_idle(self):
        from mikazuki.agent_service import read_registration
        if read_registration(self.port)["mode"] != "headless":
            raise AgentError("NOT_HEADLESS")
        return self._exchange("POST", "/api/agent/shutdown", None, control=True)

    def request(self, method, path, *, params=None, json=None):
        if method not in ("GET", "POST") or not re.fullmatch(r"/api/agent/[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", path):
            raise AgentError("INVALID_TOOL_ROUTE")
        if not re.fullmatch(r"nta1_[0-9a-f]{32}\.[A-Za-z0-9_-]{43}", self._token or ""):
            raise AgentError("TOKEN_REQUIRED")
        if params:
            path += "?" + urlencode(params, doseq=True)
        body = codec.dumps(json, allow_nan=False).encode() if json is not None else None
        return self._exchange(method, path, body)

    def _exchange(self, method, path, body, control=False):
        from mikazuki.agent_service import read_registration
        registration = read_registration(self.port)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        # Confirm ownership before sending the bearer, on this same socket.
        conn.auto_open = False
        try:
            conn.connect()
            challenge = secrets.token_hex(24)
            conn.request("GET", "/api/agent/identity?challenge=" + challenge)
            result = _decode(conn.getresponse())
            expected = proof(registration["key"], self.port, challenge)
            if (result.get("instance_id") != INSTANCE_ID or result.get("pid") != registration["pid"]
                    or not isinstance(result.get("proof"), str)
                    or not hmac.compare_digest(result["proof"].encode(), expected.encode())):
                raise AgentError("INSTANCE_MISMATCH")
            if method is None:
                return {k: result[k] for k in ("instance_id", "pid", "version")}
            if conn.sock is None:
                raise AgentError("SERVER_DISCONNECTED")
            conn.sock.settimeout(300)
            headers = {"X-Local-Control": registration["key"]} if control else {
                "Authorization": "Bearer " + self._token, "Content-Type": "application/json"}
            conn.request(method, path, body=body, headers=headers)
            return _decode(conn.getresponse())
        except (OSError, http.client.HTTPException) as exc:
            raise AgentError("CHECK_SUBMISSION" if method == "POST" else "SERVER_UNAVAILABLE") from exc
        finally:
            conn.close()
