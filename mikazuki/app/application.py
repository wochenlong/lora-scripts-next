import asyncio
import mimetypes
import os
import re
import sys
import webbrowser
from contextlib import asynccontextmanager, ExitStack
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from mikazuki.app.config import app_config
from mikazuki.app.api import load_schemas, load_presets
from mikazuki.app.api import router as api_router
from mikazuki import agent_service
# from mikazuki.app.ipc import router as ipc_router
from mikazuki.app.proxy import router as proxy_router
from mikazuki.utils.devices import check_torch_gpu
from mikazuki.launch_utils import ensure_frontend_dist
from mikazuki.spa import (
    should_fallback_to_spa,
)

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

# Dist bundles patched in-repo keep the same content hash filename; do not
# treat them as immutable or browsers keep stale JS after git pull / release update.
_IN_PLACE_PATCHED_DIST_ASSETS = frozenset({
    "/assets/app.547295de.js",
    "/assets/layout.96d49288.js",
})


def frontend_dist_path() -> Path:
    frontend_dist = Path(os.environ.get("MIKAZUKI_FRONTEND_DIST", "frontend/dist"))
    if not frontend_dist.is_absolute():
        frontend_dist = Path.cwd() / frontend_dist
    return frontend_dist


_FRONTEND_DIST = frontend_dist_path()
_DEFAULT_START_PAGE = "/lora/sd3.html"


class SPAStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as ex:
            if should_fallback_to_spa(path, ex.status_code):
                return await super().get_response("index.html", scope)
            else:
                raise ex


_BROWSER_CANDIDATES = {
    "chrome": [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ],
    "edge": [
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
    ],
}


def _resolve_browser():
    """Resolve --browser shortcut (chrome/edge) to a webbrowser controller."""
    name = os.environ.get("MIKAZUKI_BROWSER", "").lower()
    if not name or name == "default":
        return webbrowser
    candidates = _BROWSER_CANDIDATES.get(name, [])
    for path in candidates:
        if os.path.isfile(path):
            return webbrowser.get(f'"{path}" %s')
    return webbrowser


def _start_url() -> str:
    page = os.environ.get("MIKAZUKI_START_PAGE", _DEFAULT_START_PAGE).strip() or _DEFAULT_START_PAGE
    if not page.startswith("/"):
        page = f"/{page}"
    host = os.environ["MIKAZUKI_HOST"]
    host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return f'http://{host}:{os.environ["MIKAZUKI_PORT"]}{page}'


async def _async_update_check():
    from mikazuki.update_check import check_update, log_update_notice
    try:
        await asyncio.to_thread(check_update)
        log_update_notice()
    except Exception:
        pass


async def app_startup():
    app_config.load_config()

    from mikazuki.tasks import tm
    tm.enable_persistence()
    tm.restore_queue()

    await load_schemas()
    await load_presets()
    await asyncio.to_thread(check_torch_gpu)

    asyncio.create_task(_async_update_check())

    # Re-activate marketplace plugins the user left enabled: their runtimes
    # are child processes that died with the previous host process, so without
    # this the floating panel shows a still-enabled plugin as "not ready"
    # until a manual restart. Fire-and-forget — a plugin runtime can take up
    # to its startup timeout, and a broken one must never block app startup.
    from mikazuki.plugin_marketplace.api import startup_apply_trust_update, startup_resume_enabled

    # P1-5: chain-verified trust update (rotation/revocation) BEFORE plugin
    # resume, so everything that follows verifies against the new trust.
    # Fast file IO; never raises (a broken update keeps the shipped trust).
    startup_apply_trust_update()
    asyncio.create_task(asyncio.to_thread(startup_resume_enabled))

    open_browser = os.environ.get("MIKAZUKI_OPEN_BROWSER")
    if open_browser == "1" or (
        open_browser is None
        and sys.platform == "win32"
        and os.environ.get("MIKAZUKI_DEV", "0") != "1"
    ):
        from mikazuki.log import log as app_log

        browser = _resolve_browser()
        if browser is not webbrowser:
            app_log.info(f"Using browser: {os.environ.get('MIKAZUKI_BROWSER', 'default')}")

        browser.open(_start_url())
        # The integrated monitor stays inside the GUI, without a separate tab.


async def _resume_shared_local_model():
    from mikazuki.llm.runtime import llm_service, get_local_vision_service
    from mikazuki.log import log as app_log
    try:
        if not llm_service.config(masked=True).get("local_fallback_enabled", True):
            return
        service = get_local_vision_service()
        # A newly-created manager starts unverified even when its pinned
        # assets already exist on disk. Reconcile first so restart recovery
        # can validate those assets without downloading anything.
        await service.reconcile_installation()
        status = service.status()
        if status.get("installed") and status.get("runtime_installed"):
            await service.start_runtime()
    except Exception:
        app_log.warning("共享本地模型恢复失败，请在API设置中检查并重试")


async def _shutdown_shared_llm():
    from mikazuki.tagger.caption_job import caption_job_manager
    from mikazuki.tag_translation.runtime import translation_manager
    from mikazuki.llm import runtime as llm_runtime
    if caption_job_manager.is_busy():
        caption_job_manager.cancel()
    thread = caption_job_manager._thread
    if thread and thread.is_alive():
        await asyncio.to_thread(thread.join, 10)
    workers = list(translation_manager._workers)
    for worker in workers:
        worker.cancel()
    if workers:
        await asyncio.gather(*workers, return_exceptions=True)
    service = llm_runtime._local_vision_service
    if service is not None:
        await service.shutdown()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await asyncio.to_thread(ensure_frontend_dist)
    resume_task = None
    try:
        await app_startup()
        resume_task = asyncio.create_task(_resume_shared_local_model())
        port = os.getenv("MIKAZUKI_PORT", "")
        with ExitStack() as stack:
            if (port.isdigit() and 0 < int(port) <= 65535
                    and os.getenv("MIKAZUKI_HOST") in ("127.0.0.1", "localhost", "0.0.0.0")):
                try:
                    stack.enter_context(agent_service.registration(app, int(port), "desktop"))
                except (OSError, ValueError):
                    from mikazuki.log import log
                    log.warning("Local Agent discovery unavailable. Desktop training is still available.")
            yield
    finally:
        if resume_task and not resume_task.done():
            resume_task.cancel()
            await asyncio.gather(resume_task, return_exceptions=True)
        await _shutdown_shared_llm()


app = FastAPI(lifespan=lifespan)
app.include_router(agent_service.router)
app.include_router(proxy_router)


cors_config = os.environ.get("MIKAZUKI_APP_CORS", "")
if cors_config != "":
    if cors_config == "1":
        cors_config = ["http://localhost:8004", "*"]
    else:
        cors_config = cors_config.split(";")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_config,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.middleware("http")
async def redirect_vuepress_md_to_html(request, call_next):
    """VuePress sidebar links use *.md; vendored dist only ships *.html."""
    path = request.url.path
    if request.method == "GET" and path.endswith(".md"):
        html_path = f"{path[:-3]}.html"
        rel = html_path.lstrip("/")
        if (_FRONTEND_DIST / rel).is_file():
            query = request.url.query
            target = f"{html_path}?{query}" if query else html_path
            return RedirectResponse(url=target, status_code=302)
    return await call_next(request)


@app.middleware("http")
async def add_cache_control_header(request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/agent/"):
        response.headers["Cache-Control"] = "no-store"
        return response
    if (
        path.endswith(".html")
        or path in _IN_PLACE_PATCHED_DIST_ASSETS
        or path.endswith("/assets/tagger-progress.js")
        or path.endswith("/assets/sd-trainer-brand.js")
        or path.endswith("/assets/dataset-editor.js")
        or path.endswith("/assets/dataset-editor.css")
        or path.endswith("/assets/dataset-editor-entry.js")
    ):
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    elif re.search(r"-[A-Za-z0-9_-]{8}\.(js|css|webp)$", path):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        response.headers["Cache-Control"] = "max-age=0"
    return response

app.include_router(api_router, prefix="/api")
from mikazuki.networking.api import router as network_router
app.include_router(network_router, prefix="/api")
# app.include_router(ipc_router, prefix="/ipc")

_TRAIN_LOG_HTML = Path(__file__).resolve().parent.parent / "static" / "train_log.html"


@app.get("/train-log")
async def train_log_viewer():
    """Fullscreen training log viewer (SSE). Embed: <iframe src="/train-log?task_id=…" />."""
    if not _TRAIN_LOG_HTML.is_file():
        raise HTTPException(status_code=404, detail="train_log.html not found")
    return FileResponse(str(_TRAIN_LOG_HTML))


@app.get("/lora/sdxl.html")
async def lora_sdxl_redirect():
    """Legacy SDXL page → unified Stable Diffusion (master) entry."""
    return RedirectResponse(url="/lora/master.html", status_code=302)


@app.get("/lora/anima-fast")
async def lora_anima_fast_redirect():
    """VuePress alias without .html → static dist page."""
    return RedirectResponse(url="/lora/anima-fast.html", status_code=302)


@app.get("/")
async def index():
    return FileResponse(str(_FRONTEND_DIST / "index.html"))


@app.get("/favicon.ico", response_class=FileResponse)
async def favicon():
    return FileResponse("assets/favicon.ico")

app.mount("/", SPAStaticFiles(directory=str(_FRONTEND_DIST), html=True, check_dir=False), name="static")
