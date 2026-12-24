"""Opt-in protocol smoke using installed Codex. No prompt, model inference, download or training."""
import json
import os
from pathlib import Path
from queue import Queue
import shutil
import subprocess
import sys
from threading import Thread

import pytest
import toml


@pytest.mark.skipif(os.getenv("NEXT_TRAINER_CODEX_SMOKE") != "1", reason="requires local Codex CLI")
def test_codex_stdio_read_only(tmp_path):
    root = Path(__file__).resolve().parents[1]
    codex = shutil.which("codex")
    assert codex
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "COMSPEC", "WINDIR", "TEMP", "TMP", "PATHEXT", "SYSTEMDRIVE", "LANG"}}
    env.update(HOME=str(tmp_path), USERPROFILE=str(tmp_path), CODEX_HOME=str(tmp_path),
               APPDATA=str(tmp_path), LOCALAPPDATA=str(tmp_path), PYTHONUTF8="1",
               NEXT_TRAINER_AGENT_QUEUE_FILE=str(tmp_path / "queue.json"),
               HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1", NO_PROXY="127.0.0.1")
    cli = [sys.executable, "-m", "mikazuki.agent_cli"]

    def command(*args):
        return json.loads(subprocess.check_output([*cli, *args], cwd=root, env=env, timeout=60))

    grant = command("pair", "codex", "--scope", "jobs.read", "--ttl", "300")
    env["NEXT_TRAINER_TOKEN"] = grant["token"]
    snippet = command("codex-config")["toml"]
    assert grant["token"] not in snippet
    server = toml.loads(snippet)["mcp_servers"]["next_trainer"]
    server["env_vars"].extend(["USERPROFILE", "HOME", "NEXT_TRAINER_AGENT_QUEUE_FILE"])
    (tmp_path / "config.toml").write_text(toml.dumps({
        "mcp_servers": {"trainer": server}, "analytics": {"enabled": False}, "check_for_update_on_startup": False,
    }), encoding="utf8")
    process = subprocess.Popen([codex, "app-server"], cwd=tmp_path, env=env, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    responses = Queue()

    def reader():
        for line in process.stdout:
            responses.put(json.loads(line))
        responses.put(None)

    Thread(target=reader, daemon=True).start()

    def rpc(method, params, num=None):
        request = dict(jsonrpc="2.0", method=method, params=params)
        if num is not None:
            request["id"] = num
        process.stdin.write(json.dumps(request).encode() + b"\n")
        process.stdin.flush()
        if num is None:
            return
        while True:
            msg = responses.get(timeout=40)
            assert msg is not None
            if msg.get("id") == num:
                if "error" in msg:
                    pytest.fail(f"{method} returned {msg['error']['code']}")
                return msg["result"]

    try:
        rpc("initialize", dict(clientInfo=dict(name="local-acceptance", version="1")), 1)
        rpc("initialized", {})
        thread = rpc("thread/start", dict(ephemeral=True, cwd=str(tmp_path)), 2)["thread"]["id"]
        results = rpc("mcpServerStatus/list", dict(threadId=thread, serverName="trainer"), 3)
        names = set(next(i for i in results["data"] if i["name"] == "trainer")["tools"])
        assert "training_history" in names and "submit_training" not in names
        result = rpc("mcpServer/tool/call", dict(server="trainer", threadId=thread,
                                                 tool="training_history", arguments={}), 4)
        assert not result.get("isError")
        assert json.loads(result["content"][0]["text"])["items"] == []
    finally:
        process.stdin.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=10)
        command("revoke", grant["client_id"])
        command("stop")
