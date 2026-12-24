"""MCP wire fixtures driven by the actual router, with no worker or GPU."""
import asyncio
import io
import json
import os
import subprocess
import sys

import httpx
import pytest
from fastapi import FastAPI

from mikazuki import agent_access, agent_mcp as mcp
from mikazuki.agent_http import AgentError, Client
from mikazuki.app.api import router


def test_preview_image_block(monkeypatch):
    session = mcp._Session(None)
    session.version, session.ready = "2025-06-18", True
    monkeypatch.setattr(mcp, "invoke", lambda *_: {"preview_id": "p", "mime": "image/png", "data": "YWJj"})
    result = session.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": "read_preview"}})["result"]
    assert result["structuredContent"] == {"preview_id": "p"}
    assert result["content"][1] == {"type": "image", "mimeType": "image/png", "data": "YWJj"}


class LocalAPI:
    def __init__(self, grant):
        self.grant = grant
        self.calls = []
        self.app = FastAPI()
        self.app.include_router(router, prefix="/api")

    def capabilities(self):
        async def load():
            transport = httpx.ASGITransport(app=self.app, client=("127.0.0.1", 10000))
            headers = {"Authorization": "Bearer " + self.grant["token"]}
            async with httpx.AsyncClient(transport=transport, base_url="http://localhost:28000") as api:
                response = await api.get("/api/agent/capabilities", headers=headers)
            if response.status_code != 200:
                raise AgentError(response.json()["detail"]["code"], response.status_code)
            return response.json()
        return asyncio.run(load())

    def request(self, method, path, *, params=None, json=None):
        self.calls.append((method, path, params, json))
        return {"instance_id": agent_access.INSTANCE_ID, "job_id": "original-id", "message": "完成"}


@pytest.fixture
def local(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_access, "_ROOT", tmp_path / "grants")
    return LocalAPI(agent_access.pair("codex", agent_access.SCOPES, [tmp_path]))


def frame(method, request_id=None, **params):
    data = dict(jsonrpc="2.0", method=method, params=params)
    if request_id is not None:
        data["id"] = request_id
    return json.dumps(data).encode() + b"\n"


def wire(local, *frames):
    output = io.BytesIO()
    mcp._serve(local, io.BytesIO(b"".join(frames)), output)
    return [json.loads(line) for line in output.getvalue().splitlines()]


HELLO = frame("initialize", 0, protocolVersion="2025-06-18")
READY = frame("notifications/initialized")


def test_remote_setup_hints(local):
    hints = {t["name"]: t["annotations"]["openWorldHint"] for t in mcp._list(local)["tools"]}
    assert hints["prepare_moss"] and hints["prepare_kohya"] and not hints["training_history"]


def test_stdio_and_real_descriptions(local, tmp_path):
    result = wire(local, HELLO, READY, frame("tools/list", "list"),
                  frame("tools/call", 2, name="get_resources"), frame("ping", 3))
    assert [response["id"] for response in result] == [0, "list", 2, 3]
    assert result[0]["result"]["protocolVersion"] == "2025-06-18"
    tools = {t["name"]: t for t in result[1]["result"]["tools"]}
    assert set(tools) == set(mcp._HELP)
    assert tools["get_job"]["annotations"]["readOnlyHint"]
    assert not tools["cancel_job"]["annotations"]["readOnlyHint"]
    assert str(tmp_path.parent) not in str(tools)
    assert tmp_path.name in tools["prepare_dataset"]["description"]
    assert local.grant["token"] not in str(result)
    assert tools["submit_training"]["inputSchema"]["properties"]["call_id"]["pattern"].endswith("$")
    payload = result[2]["result"]
    assert not payload["isError"] and result[3]["result"] == {}
    assert payload["structuredContent"] == json.loads(payload["content"][0]["text"])
    assert payload["structuredContent"]["message"] == "完成"
    assert local.calls == [("GET", "/api/agent/resources", {}, None)]


def test_revoked_and_readonly(local):
    local.grant = agent_access.pair("read", ["jobs.read"])
    listing = mcp._list(local)
    assert {t["name"] for t in listing["tools"]} == {"get_job", "list_jobs", "get_job_logs",
                                                    "training_history", "diagnose_job"}
    with pytest.raises(AgentError, match="TOOL_UNAVAILABLE"):
        mcp.invoke(local, "cancel_job", {"job_id": "job"})
    agent_access.revoke(local.grant["client_id"])
    call = frame("tools/call", 7, name="list_jobs")
    result = wire(local, HELLO, READY, call, frame("tools/list", 8))
    error = result[1]["result"]
    assert error["isError"] and error["structuredContent"]["status"] == 401
    assert result[2]["error"]["message"] == "AGENT_UNAUTHORIZED"
    assert not local.calls


def test_delivery_shapes(local):
    config = {"config": {"resolution": "384,384"}}
    cases = [
        ("get_job_logs", {"job_id": "foo", "limit": 1}, "GET", "jobs/foo/logs", {"limit": 1}, None),
        ("cancel_job", {"job_id": "foo"}, "POST", "jobs/foo/cancel", {}, None),
        ("trial_tag", {"key": "k", "body": {}}, "POST", "preparations/k/trial", {}, {}),
        ("batch_tag", {"key": "k"}, "POST", "preparations/k/batch", {}, None),
        ("plan_training", config, "POST", "training/plan", None, config),
        ("get_submission", {"call_id": "job-xyz"}, "GET", "submissions/job-xyz", {}, None),
    ]
    for name, arguments, method, path, params, body in cases:
        assert mcp.invoke(local, name, arguments)["job_id"] == "original-id"
        assert local.calls[-1] == (method, "/api/agent/" + path, params, body)


def test_no_path_injection_unknown_fields_or_unauthorized_calls(local):
    for name, arguments in [
        ("get_job", {}), ("get_job", {"job_id": "../resources"}), ("get_job", {"job_id": "%2e%2e"}),
        ("trial_tag", {"key": "k", "body": {"url": "x"}}), ("get_resources", {"cmd": "x"}),
        ("cancel_job", {"job_id": ["many"]}), ("shell", {}), ("get_job_logs", {"job_id": "x", "limit": [1]}),
        ("inspect_dataset", {"source_root": False}), ("get_training_catalog", {"root": "2"}),
        ("trial_tag", {"key": "k", "body": {"runtime": "remote"}}),
        ("get_job_logs", {"job_id": "x", "limit": 500}),
    ]:
        with pytest.raises(AgentError):
            mcp.invoke(local, name, arguments)
    assert not local.calls


def test_rejected_frames_never_dispatch(local):
    method = "tools/call"
    request = dict(name="cancel_job", arguments={"job_id": "untrusted"})
    result = wire(local, b"{bad\n", frame(method, 1, **request), HELLO, READY, frame(method, **request),
                  frame(method, 2, name="shell"), frame("not-found", 3),
                  frame(method, 4, name="cancel_job", arguments=[]))
    assert [r["error"]["code"] for r in result if "error" in r] == [-32700, -32002, -32602, -32601, -32602]
    assert not local.calls


def test_invalid_routes_and_scope_drift(local, monkeypatch):
    caps = local.capabilities()
    tool = next(t for t in caps["tools"] if t["id"] == "plan_training")
    monkeypatch.setattr(local, "capabilities", lambda: caps)
    tool["path"] = "/api/agent/../run"
    with pytest.raises(AgentError, match="INVALID_CAPABILITIES"):
        mcp.invoke(local, "plan_training", {"config": {}})
    caps["scopes"].remove("datasets.write")
    with pytest.raises(AgentError, match="TOOL_UNAVAILABLE"):
        mcp.invoke(local, "plan_training", {"config": {}})
    assert not local.calls


def test_no_network_for_remote_url():
    with pytest.raises(AgentError, match="INVALID_LOCAL_URL"):
        Client("http://example.invalid:1234", "private")


def test_stdio_process_handshake_and_eof():
    # No HTTP requests are needed for initialization or ping.
    proc = subprocess.run([sys.executable, "-m", "mikazuki.agent_mcp"],
                          env=dict(os.environ, NEXT_TRAINER_URL="http://127.0.0.1:40000",
                                   NEXT_TRAINER_TOKEN="private"),
                          input=HELLO + READY + frame("ping", "last"), timeout=10, capture_output=True)
    assert proc.returncode == 0, proc.stderr
    assert b"private" not in proc.stderr + proc.stdout
    assert [json.loads(s)["id"] for s in proc.stdout.splitlines()] == [0, "last"]
