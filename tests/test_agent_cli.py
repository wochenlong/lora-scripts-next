"""Local service and grant checks. These do not run training or download assets."""
import json
import os
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from mikazuki import agent_service, agent_cli
from mikazuki.agent_http import Client, AgentError

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("url", ["https://127.0.0.1:28000", "http://127.0.0.1:0", "http://localhost:8",
                                  "http://127.0.0.1:123@host", "http://127.0.0.1:65536", "http://host:8000"])
def test_loopback_only(url):
    with pytest.raises(AgentError, match="INVALID_LOCAL_URL"):
        Client(url, "")


def test_no_silent_selection(monkeypatch):
    monkeypatch.setattr(agent_service, "discover", lambda: [{"url": "first"}, {"url": "second"}])
    with pytest.raises(AgentError, match="SELECT_INSTANCE"):
        agent_service.select()


def test_occupied_port(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_service.agent_access, "_ROOT", tmp_path)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        with pytest.raises(AgentError, match="PORT_IN_USE"):
            agent_cli.launch(sock.getsockname()[1])


def test_never_sends_token_to_wrong_service(monkeypatch):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread

    seen = []

    class Other(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers.get("Authorization"))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{}")

    monkeypatch.setattr(agent_service, "read_registration", lambda _: {"key": "0" * 64, "pid": 10})
    with HTTPServer(("127.0.0.1", 0), Other) as server:
        thread = Thread(target=server.handle_request, daemon=True)
        thread.start()
        client = Client(f"http://127.0.0.1:{server.server_port}", "nta1_" + "0" * 32 + "." + "a" * 43)
        with pytest.raises(AgentError, match="INSTANCE_MISMATCH"):
            client.capabilities()
        thread.join(2)
    assert seen == [None]


def test_concurrent_launch_and_reconnect(tmp_path):
    env = dict(os.environ, HOME=str(tmp_path), USERPROFILE=str(tmp_path),
               MIKAZUKI_TASK_QUEUE_FILE=str(tmp_path / "queue.json"), PYTHONUTF8="1")
    for key in ("NEXT_TRAINER_URL", "NEXT_TRAINER_TOKEN", "NEXT_TRAINER_LAUNCH_ID"):
        env.pop(key, None)

    def cli(*args, token=None, expected=0):
        result = subprocess.run([sys.executable, "-m", "mikazuki.agent_cli", *args],
                                cwd=ROOT, env=dict(env, NEXT_TRAINER_TOKEN=token or ""),
                                capture_output=True, timeout=80)
        assert result.returncode == expected, result.stderr[-500:]
        return json.loads(result.stdout)

    assert cli("doctor", "--json")["instances"] == []
    assert not (tmp_path / ".next-trainer" / "agent").exists()
    grant = cli("pair", "local", "--scope", "jobs.read")
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            runs = list(pool.map(lambda _: cli("start"), range(2)))
        assert runs[0]["pid"] == runs[1]["pid"]
        assert sorted(r["reused"] for r in runs) == [False, True]
        assert cli("capabilities", token=grant["token"])["scopes"] == ["jobs.read"]
        cli("revoke", grant["client_id"])
        assert cli("capabilities", token=grant["token"], expected=1)["status"] == 401
    finally:
        cli("stop")
    for _ in range(10):
        if not cli("doctor")["instances"]:
            break
        time.sleep(.1)
    else:
        pytest.fail("headless process did not shut down")
