"""Local CLI for Next Trainer. No GUI, no network installation and no inline bearer arguments."""
import argparse
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from mikazuki import agent_access, agent_service
from mikazuki.agent_http import AgentError, Client
from mikazuki.instance_identity import INSTANCE_ID

PROJECT = Path(__file__).resolve().parents[1]


def version():
    from mikazuki.update_check import local_version
    return local_version()


def launch(port=0):
    with agent_service.startup_lock():
        found = agent_service.select()
        if found:
            if port and found["url"] != f"http://127.0.0.1:{port}":
                raise AgentError("INSTANCE_ALREADY_RUNNING", detail=found)
            return dict(found, reused=True)
        if port:
            with socket.socket() as check:
                try:
                    check.bind(("127.0.0.1", port))
                except OSError:
                    raise AgentError("PORT_IN_USE", detail={"port": port}) from None
        env = os.environ.copy()
        env["NEXT_TRAINER_LAUNCH_ID"] = secrets.token_hex(16)
        env.pop("NEXT_TRAINER_TOKEN", None)
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
        process = subprocess.Popen(
            [sys.executable, "-m", "mikazuki.agent_cli", "serve", "--port", str(port)],
            cwd=PROJECT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **options)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise AgentError("START_FAILED", detail={"hint": "Run serve in the foreground"})
            try:
                found = agent_service.select()
            except AgentError as exc:
                if exc.code != "INSTANCE_UNAVAILABLE":
                    raise
            else:
                if found:
                    from mikazuki.agent_http import parse_port
                    entry = agent_service.read_registration(parse_port(found["url"]))
                    if entry.get("launcher") == env["NEXT_TRAINER_LAUNCH_ID"]:
                        return dict(found, reused=False)
                    raise AgentError("INSTANCE_ALREADY_RUNNING", detail=found)
            time.sleep(0.2)
        raise AgentError("START_TIMEOUT", detail={"pid": process.pid, "hint": "Run doctor before retrying"})


def _arguments():
    parser = argparse.ArgumentParser(prog="next-trainer", description=__doc__)
    parser.add_argument("--version", action="version", version=version())
    cmds = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("doctor", "Inspect this installation and registered servers without starting one"),
        ("start", "Reuse a server or start an independent loopback service"),
        ("serve", "Run an Agent-only backend in the foreground"),
        ("stop", "Stop the local headless service only when idle"),
        ("held", "List or discard a restored, suspended headless job"),
        ("capabilities", "Describe granted tools and schemas"),
        ("call", "Invoke a granted tool with a JSON object, default stdin"),
        ("mcp", "Serve MCP on stdio, reusing or starting a local backend"),
        ("codex-config", "Print a Codex MCP configuration snippet without credentials"),
        ("pair", "Issue a scoped credential from a trusted terminal"),
        ("revoke", "Revoke a credential by client ID"),
    ):
        cmd = cmds.add_parser(name, help=help_text)
        if name not in ("serve", "mcp"):
            cmd.add_argument("--json", action="store_true", help="JSON is the default output")
        if name in ("start", "serve"):
            cmd.add_argument("--port", type=int, default=0, help="0 chooses an available port")
        if name == "held":
            cmd.add_argument("--discard", metavar="JOB_ID")
        if name in ("call", "capabilities", "mcp", "stop", "held"):
            cmd.add_argument("--url", default=os.getenv("NEXT_TRAINER_URL"),
                             help="Pin a registered loopback URL when multiple instances are running")
        if name == "call":
            cmd.add_argument("tool")
            cmd.add_argument("--input", default="-", help="UTF-8 JSON file, or - for stdin")
        if name == "pair":
            cmd.add_argument("client")
            cmd.add_argument("--scope", choices=sorted(agent_access.SCOPES), action="append", required=True)
            cmd.add_argument("--root", action="append", default=[])
            cmd.add_argument("--ttl", type=int, default=86400)
        if name == "revoke":
            cmd.add_argument("client_id")
    return parser.parse_args()


def execute(args, token):
    if args.command == "codex-config":
        import toml
        entry = dict(command=sys.executable, cwd=str(PROJECT), args=["-m", "mikazuki.agent_cli", "mcp"],
                     env_vars=["NEXT_TRAINER_TOKEN"])
        return {"toml": toml.dumps({"mcp_servers": {"next_trainer": entry}})}
    if args.command == "doctor":
        from mikazuki.engines.kohya.settings import runtime
        from mikazuki.system_resources import collect_resources
        return dict(version=version(), instance_id=INSTANCE_ID, instances=agent_service.discover(),
                    resources=collect_resources(), python=sys.version.split()[0],
                    kohya_standalone_python_found=runtime().python.is_file(),
                    next="Run capabilities with a grant, then check the model and dry-run before submission")
    if args.command == "pair":
        return agent_access.pair(args.client, args.scope, args.root, args.ttl)
    if args.command == "revoke":
        agent_access.revoke(args.client_id)
        return {"revoked": args.client_id}
    if args.command in ("start", "serve"):
        if not 0 <= args.port <= 65535:
            raise AgentError("INVALID_PORT")
        if args.command == "start":
            return launch(args.port)
        if agent_service.discover():
            raise AgentError("INSTANCE_ALREADY_RUNNING")
        agent_service.serve(args.port)
        return
    if args.command in ("stop", "held"):
        found = agent_service.select(args.url)
        if not found:
            return {"running": False}
        if args.command == "held":
            return Client(found["url"], "").held(args.discard)
        return Client(found["url"], "").stop_idle()
    if not token:
        raise AgentError("TOKEN_REQUIRED")
    found = agent_service.select(args.url)
    if not found:
        if args.command != "mcp":
            raise AgentError("SERVER_NOT_RUNNING", detail={"hint": "Run next-trainer start"})
        found = launch()
    client = Client(found["url"], token)
    if args.command == "capabilities":
        return client.capabilities()
    from mikazuki import agent_mcp
    if args.command == "mcp":
        agent_mcp.run(found["url"], token)
        return
    if args.input == "-":
        raw = sys.stdin.buffer.read(1048577)
    else:
        file = Path(os.getenv("NEXT_TRAINER_CALLER", ".")) / args.input
        with file.open("rb") as stream:
            raw = stream.read(1048577)
    if len(raw) > 1048576:
        raise AgentError("INPUT_TOO_LARGE")
    arguments = json.loads(raw.decode("utf-8-sig") or "{}")
    if not isinstance(arguments, dict):
        raise AgentError("INVALID_ARGUMENTS")
    return agent_mcp.invoke(client, args.tool, arguments)


def main():
    token = os.environ.pop("NEXT_TRAINER_TOKEN", "")
    args = _arguments()
    if args.command == "serve":
        os.chdir(PROJECT)
    try:
        result = execute(args, token)
        if result is not None:
            print(json.dumps(result, allow_nan=False))
        return 0
    except AgentError as exc:
        error = dict(code=exc.code, status=exc.status, detail=exc.detail)
    except (ValueError, TypeError, RecursionError):
        error = {"code": "INVALID_ARGUMENTS"}
    except sqlite3.Error:
        error = {"code": "START_LOCK_UNAVAILABLE"}
    except OSError:
        error = {"code": "LOCAL_IO_ERROR"}
    print(json.dumps(error), file=sys.stderr if args.command in ("serve", "mcp") else sys.stdout)
    return 1


if __name__ == "__main__":
    sys.exit(main())
