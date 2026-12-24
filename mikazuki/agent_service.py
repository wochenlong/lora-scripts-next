"""Instance registration shared by the desktop backend and local Agent server."""
import json
import os
import re
import secrets
import sqlite3
import stat
from contextlib import closing, contextmanager
from pathlib import Path

import psutil
from fastapi import APIRouter, FastAPI, HTTPException, Request

from mikazuki import agent_access
from mikazuki.agent_http import AgentError, Client, proof
from mikazuki.instance_identity import INSTANCE_ID

router = APIRouter(prefix="/api/agent")


def directory(create=False):
    path = agent_access._ROOT / "services"
    if create:
        path.mkdir(parents=True, mode=0o700, exist_ok=True)
    return agent_access._safe_root(path)


def read_registration(port):
    try:
        path = directory() / f"{int(port)}.json"
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError
        entry = json.loads(path.read_text("utf8"))
        if (entry["instance_id"] != INSTANCE_ID or entry["port"] != port
                or not re.fullmatch("[0-9a-f]{64}", entry["key"])
                or psutil.Process(entry["pid"]).create_time() != entry["birth"]):
            raise ValueError
        return entry
    except (ValueError, KeyError, TypeError, OSError, psutil.Error) as exc:
        raise AgentError("NO_LIVE_REGISTRATION") from exc


@contextmanager
def registration(app, port, mode):
    from mikazuki.update_check import local_version
    path = directory(True) / f"{port}.json"
    entry = dict(pid=os.getpid(), birth=psutil.Process().create_time(), port=port,
                 mode=mode, key=secrets.token_hex(32), instance_id=INSTANCE_ID, version=local_version())
    entry["launcher"] = os.environ.pop("NEXT_TRAINER_LAUNCH_ID", "")
    temporary = path.with_suffix("." + secrets.token_hex(12))
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(entry, f)
    app.state.agent_registration = entry
    temporary.replace(path)
    try:
        yield
    finally:
        app.state.agent_registration = None
        try:
            if read_registration(port)["key"] == entry["key"]:
                path.unlink()
        except (OSError, AgentError):
            pass


@router.get("/identity", include_in_schema=False)
def identity(request: Request, challenge: str):
    entry = getattr(request.app.state, "agent_registration", None)
    if not entry or not agent_access._local(request) or not re.fullmatch("[a-f0-9]{48}", challenge):
        raise HTTPException(403, "LOCAL_CLIENT_REQUIRED")
    return dict(instance_id=INSTANCE_ID, pid=entry["pid"], version=entry["version"],
                proof=proof(entry["key"], entry["port"], challenge))


def discover():
    if not (agent_access._ROOT / "services").is_dir():
        return []
    found = []
    for file in sorted(directory().glob("*.json")):
        if not re.fullmatch("[1-9][0-9]{0,4}", file.stem) or int(file.stem) > 65535:
            continue
        port = int(file.stem)
        try:
            entry = read_registration(port)
        except AgentError:
            continue
        url = f"http://127.0.0.1:{port}"
        try:
            details = Client(url, "").probe()
        except AgentError as exc:
            raise AgentError("INSTANCE_UNAVAILABLE", detail={"port": port}) from exc
        found.append(dict(details, url=url, mode=entry["mode"]))
    return found


def select(url=None):
    from mikazuki.agent_http import parse_port
    if url:
        port = parse_port(url)
        return dict(Client(url, "").probe(), url=url, mode=read_registration(port)["mode"])
    found = discover()
    if len(found) > 1:
        raise AgentError("SELECT_INSTANCE", detail={"instances": found})
    return found[0] if found else None


@contextmanager
def startup_lock(name="startup"):
    # The OS releases the sqlite lock if the launching CLI crashes.
    with closing(sqlite3.connect(directory(True) / (name + ".sqlite3"), timeout=60)) as db:
        db.execute("BEGIN IMMEDIATE")
        yield


def headless_app(port):
    from contextlib import asynccontextmanager
    from mikazuki import agent_catalog, agent_jobs, agent_plan, agent_preparation, agent_submissions
    from mikazuki import agent_operations, agent_setup, agent_resume
    from mikazuki.app.config import app_config
    from mikazuki.tasks import tm, TaskStatus

    @asynccontextmanager
    async def lifespan(app):
        from contextlib import ExitStack
        with ExitStack() as stack:
            with startup_lock("admission"):
                if discover():
                    raise AgentError("INSTANCE_ALREADY_RUNNING")
                app_config.load_config()
                # A desktop opened later must not overwrite this process's queue.
                tm.enable_persistence(os.getenv("NEXT_TRAINER_AGENT_QUEUE_FILE") or Path("logs/agent_task_queue.json"))
                tm.restore_queue()
                stack.enter_context(registration(app, port, "headless"))
            yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(router)
    for routes in (agent_access.router, agent_catalog.router, agent_preparation.router,
                   agent_plan.router, agent_submissions.router, agent_operations.router, agent_setup.router,
                   agent_resume.router,
                   agent_jobs.build_router(agent_access.require_scope, INSTANCE_ID)):
        app.include_router(routes, prefix="/api")

    active = 0
    stopping = False

    def local_control(request):
        entry = app.state.agent_registration
        supplied = request.headers.get("x-local-control", "").encode()
        if not agent_access._local(request) or not secrets.compare_digest(entry["key"].encode(), supplied):
            raise HTTPException(403, "LOCAL_CONTROL_REQUIRED")

    @app.post("/api/agent/held", include_in_schema=False)
    async def held(request: Request, discard: str = ""):
        local_control(request)
        def pending(task):
            return task.status == TaskStatus.QUEUED and task.metadata.get("held")
        if discard:
            task = tm.tasks.get(discard)
            if task is None:
                raise HTTPException(404, "UNKNOWN_JOB")
            with task.lock:
                if not pending(task):
                    raise HTTPException(409, "NOT_HELD")
                tm._terminate_locked(discard, task)
        return {"held": [t.task_id for t in tm.tasks.copy().values() if pending(t)]}

    @app.post("/api/agent/shutdown", include_in_schema=False)
    async def shutdown(request: Request):
        nonlocal stopping
        local_control(request)
        if active > 1 or any(t.status in (TaskStatus.RUNNING, TaskStatus.QUEUED, TaskStatus.CREATED)
                             for t in tm.tasks.copy().values()):
            raise HTTPException(409, "SERVICE_BUSY")
        stopping = True
        app.state.server.should_exit = True
        return {"stopping": True}

    @app.middleware("http")
    async def private(request, call_next):
        nonlocal active
        from fastapi.responses import JSONResponse
        if stopping:
            return JSONResponse({"detail": "SHUTTING_DOWN"}, status_code=503)
        active += 1
        try:
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response
        finally:
            active -= 1

    return app


def serve(port):
    import socket
    import uvicorn

    with socket.socket() as sock:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError as exc:
            raise AgentError("PORT_IN_USE", detail={"port": port}) from exc
        port = sock.getsockname()[1]
        os.environ.update(MIKAZUKI_PORT=str(port), MIKAZUKI_HOST="127.0.0.1", MIKAZUKI_OPEN_BROWSER="0")
        app = headless_app(port)
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, access_log=False,
                                              proxy_headers=False, log_level="warning"))
        app.state.server = server
        server.run(sockets=[sock])
        if not server.started:
            raise AgentError("START_FAILED")
