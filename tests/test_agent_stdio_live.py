"""A real MCP client exchange through stdio, loopback and an isolated grant store."""
import json
import os
from pathlib import Path
import subprocess
import sys


def test_stdio_to_headless_service(tmp_path):
    env = dict(os.environ, USERPROFILE=str(tmp_path), HOME=str(tmp_path), PYTHONUTF8="1",
               MIKAZUKI_TASK_QUEUE_FILE=str(tmp_path / "desktop.json"),
               NEXT_TRAINER_AGENT_QUEUE_FILE=str(tmp_path / "empty.json"))
    (tmp_path / "empty.json").write_text(json.dumps([dict(task_id="old-job", status="QUEUED")]))
    for name in ("NEXT_TRAINER_TOKEN", "NEXT_TRAINER_URL", "NEXT_TRAINER_CALLER"):
        env.pop(name, None)

    def command(*args, data=None):
        proc = subprocess.run([sys.executable, "-m", "mikazuki.agent_cli", *args],
                              input=data, capture_output=True, timeout=70, env=env,
                              cwd=Path(__file__).resolve().parents[1])
        assert proc.returncode == 0, proc.stderr[-500:]
        return [json.loads(line) for line in proc.stdout.splitlines()]

    source = tmp_path / "images"
    source.mkdir()
    grant, = command("pair", "test", "--scope", "jobs.read", "--scope", "datasets.read", "--root", str(source))
    env["NEXT_TRAINER_TOKEN"] = grant["token"]

    def message(method, idx=None, **params):
        req = {"jsonrpc": "2.0", "method": method, "params": params}
        if idx is not None:
            req["id"] = idx
        return json.dumps(req).encode() + b"\n"

    messages = b"".join([
        message("initialize", 1, protocolVersion="2025-06-18", capabilities={},
                clientInfo={"name": "acceptance", "version": "1"}),
        message("notifications/initialized"),
        message("tools/list", 2),
        message("tools/call", 3, name="list_jobs", arguments={}),
        message("tools/call", 4, name="inspect_dataset", arguments={"source_root": 0}),
        message("tools/call", 5, name="submit_training", arguments={}),
    ])
    try:
        replies = command("mcp", data=messages)
        assert [x["id"] for x in replies] == [1, 2, 3, 4, 5]
        names = {item["name"] for item in replies[1]["result"]["tools"]}
        assert {"list_jobs", "inspect_dataset"} <= names
        assert not {"submit_training", "cancel_job", "prepare_dataset"}.intersection(names)
        assert replies[2]["result"]["structuredContent"]["jobs"] == []
        assert replies[3]["result"]["structuredContent"]["pairs"] == []
        assert replies[4]["error"]["code"] == -32602
        # EOF does not own the backend, which the CLI can immediately reuse.
        assert command("start")[0]["reused"]
        assert command("call", "list_jobs", data=b"{}")[0]["jobs"] == []
        assert command("call", "inspect_dataset", data=b'{"source_root":0}')[0]["pairs"] == []
    finally:
        command("revoke", grant["client_id"])
        assert command("held")[0]["held"] == ["old-job"]
        assert command("held", "--discard", "old-job")[0]["held"] == []
        assert not (tmp_path / "desktop.json").exists()
        command("stop")
