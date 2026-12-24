"""Opt-in local maintenance. Never accept URLs, shell fragments or package names."""
import hashlib
import json
import os
import shutil
import tempfile
import threading
from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import StrictStr, conint

from mikazuki import agent_access
from mikazuki.agent_job_origin import agent_job_origin
from mikazuki.agent_operations import Body, fail, tool
from mikazuki.agent_plan import _digest, _regular
from mikazuki.datasets import leases
from mikazuki.tasks import LANE_MAINTENANCE, tm

router = APIRouter(prefix="/agent/setup", tags=["agent"])
_REPO = "OpenMOSS-Team/MOSS-Image-SFT"


class Confirmation(Body):
    confirm: StrictStr = ""


class Assets(Confirmation):
    root: conint(strict=True, ge=0)
    relative: StrictStr = "."


def _confirm(body, principal, plan):
    ticket = _digest([principal.client_id, sorted(principal.scopes), plan])
    if body.confirm and body.confirm != ticket:
        fail("SETUP_PLAN_CHANGED")
    return dict(plan, confirm=ticket)


@router.post("/kohya", openapi_extra=tool("prepare_kohya", "engines.install", "jobs.read"))
def kohya(body: Confirmation, principal=Depends(agent_access.require_scope("engines.install"))):
    from mikazuki.engines.kohya import routes
    from mikazuki.engines.kohya.environment import moss_stack_error
    principal.require("jobs.read")
    runtime = routes.runtime()
    current = routes.read_status(runtime)
    state = current["state"]
    facts = current.get("facts", {})
    if state == "ready":
        if not moss_stack_error(facts.get("audit")):
            return {"state": "ready", "needed": False}
        if facts.get("mode") != "main_env":
            fail("STANDALONE_REPAIR_REQUIRED")
    if state in ("installing", "auditing"):
        fail("ENGINE_BUSY")
    if runtime.python.exists() or os.path.lexists(runtime.root / ".venv"):
        fail("STANDALONE_REPAIR_REQUIRED")
    if runtime.root.exists():
        try:
            agent_access._safe_root(runtime.root)
        except (ValueError, OSError):
            fail("UNSAFE_ENGINE_ROOT", 403)
    sources = routes.resolve_download_sources({}) or routes.DownloadSources()
    commands = routes.installation_plan(runtime, sources)
    plan = dict(engine="kohya", target="extensions/kohya", current=state, needed=True,
                source="configured package indexes", command_digest=_digest(commands), estimated_bytes=None)
    result = _confirm(body, principal, plan)
    if body.confirm:
        try:
            with agent_job_origin(principal):
                result["job_id"] = routes.start_install(runtime, sources)["task_id"]
        except (ValueError, OSError):
            fail("INSTALL_UNAVAILABLE")
    return result


def _manifest():
    return json.loads(Path(__file__).with_name("moss_sft_manifest.json").read_text("utf8"))


def _missing(root, manifest):
    files = []
    for entry in manifest["files"]:
        path = root / entry["name"]
        if os.path.lexists(path.parent):
            agent_access._safe_root(path.parent)
        if os.path.lexists(path):
            if _regular(path)[0] != entry["size"]:
                fail("EXISTING_COMPONENT_SIZE_MISMATCH")
        else:
            files.append(entry)
    return files


def _fetch(root, revision, item):
    import requests
    path = root / item["name"]
    path.parent.mkdir(exist_ok=True)
    agent_access._safe_root(path.parent)
    size = item["size"]
    if "sha256" in item:
        digest = hashlib.sha256()
        expected = item["sha256"]
    else:
        digest = hashlib.sha1(f"blob {size}\0".encode())
        expected = item["blob"]
    url = f"https://huggingface.co/{_REPO}/resolve/{revision}/{item['name']}"
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        staging = Path(temp) / "asset"
        from mikazuki.networking.policy import task_policy
        with task_policy() as policy, requests.Session() as session:
            session.trust_env = False
            proxy = policy.proxy_for(url)
            if proxy:
                session.proxies.update({"https": proxy})
            with session.get(url, stream=True, timeout=(15, 90)) as response, staging.open("xb") as f:
                response.raise_for_status()
                for chunk in response.iter_content(1024 * 1024):
                    if f.tell() + len(chunk) > size:
                        raise ValueError("size mismatch")
                    digest.update(chunk)
                    f.write(chunk)
                if f.tell() != size or digest.hexdigest() != expected:
                    raise ValueError("invalid asset")
        agent_access._safe_root(path.parent)
        os.link(staging, path)  # atomic, and never replaces an existing file


@router.post("/moss", openapi_extra=tool("prepare_moss", "assets.download", "datasets.write",
                                         "datasets.read", "jobs.read"))
def moss(body: Assets, principal=Depends(agent_access.require_scope("assets.download"))):
    principal.require("jobs.read")
    principal.require("datasets.read")
    root = principal.directory(body.root, body.relative, write=True)
    manifest = _manifest()
    try:
        missing = _missing(root, manifest)
    except (ValueError, OSError):
        fail("UNSAFE_MODEL_ROOT", 403)
    size = sum(f["size"] for f in missing)
    result = _confirm(body, principal, dict(repo=_REPO, revision=manifest["revision"], target=str(root),
                                           missing=[f["name"] for f in missing], bytes=size))
    if not body.confirm or not missing:
        return result
    if shutil.disk_usage(root).free < size:
        fail("DISK_FULL")
    lease = leases.acquire([root])
    try:
        with agent_job_origin(principal):
            task = tm.create_task([], {}, lane=LANE_MAINTENANCE, metadata={"kind": "agent_moss_download"})
        task.start_log_only()

        def worker():
            try:
                for item in missing:
                    _fetch(root, manifest["revision"], item)
                task.finish_log_only(0)
            except Exception:
                task.finish_log_only(1, ValueError("asset download failed"))
            finally:
                leases.release(lease)

        threading.Thread(target=worker, daemon=True).start()
    except Exception:
        leases.release(lease)
        raise
    return dict(result, job_id=task.task_id)
