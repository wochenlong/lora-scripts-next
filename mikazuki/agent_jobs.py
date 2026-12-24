"""Versioned, owner-scoped projections over the existing two task lanes."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from mikazuki.tasks import LANE_COMPUTE, TaskStatus, tm
from mikazuki.train_log_hub import hub
from mikazuki.utils.task_insights import read_progress


class Job(BaseModel):
    schema_version: Literal[1] = 1
    instance_id: str
    job_id: str
    native_id: str
    actor: Literal["agent"] = "agent"
    client: str
    kind: Literal["training", "caption", "installation", "download"]
    state: Literal["queued", "running", "cancelling", "cancelled", "failed", "succeeded", "interrupted"]
    error: dict[str, str] | None = None
    artifacts: list[str] | None = None
    held: bool
    cancellable: bool
    phase: str | None = None
    progress: dict[str, int] | None = None


class Jobs(BaseModel):
    schema_version: Literal[1] = 1
    instance_id: str
    jobs: list[Job]


class LogPage(BaseModel):
    schema_version: Literal[1] = 1
    instance_id: str
    job_id: str
    lines: list[str]
    next_cursor: str
    reset: bool
    has_more: bool


_STATUSES = {
    TaskStatus.CREATED: "queued", TaskStatus.QUEUED: "queued", TaskStatus.RUNNING: "running",
    TaskStatus.FINISHED: "succeeded", TaskStatus.TERMINATED: "cancelled", TaskStatus.FAILED: "failed",
}
_PHASES = frozenset({
    "preparing", "loading_model", "caching_latents", "caching_text_encoder", "training",
    "sampling", "saving", "completed", "failed", "stopped", "pending", "captioning",
    "cancelling", "cancelled", "done", "error", "cache_latents", "cache_text_encoder", "train",
})


def _visible(task, principal):
    if task is None:
        return False
    meta = task.metadata
    return (task.lane == LANE_COMPUTE or meta.get("kind") in
            {"dataset_caption", "kohya_install", "agent_moss_download"}) and (
        meta.get("actor") == "agent" and meta.get("client_id") == principal.client_id
    )


def _lookup(job_id, principal):
    task = tm.tasks.get(job_id)
    if not _visible(task, principal):
        raise HTTPException(404, "job_not_found")
    return task


def _project(task, instance_id):
    meta = task.metadata.copy()
    status = _STATUSES[task.status]
    phase = None
    progress = None
    training = task.lane == LANE_COMPUTE
    if training:
        process = getattr(task, "process", None)
        if status == "cancelled" and process is not None and process.poll() is None:
            status = "cancelling"
        phase = hub.latest_phase(task.task_id, _PHASES) or meta.get("stage")
        lines = hub.tail(task.task_id, 400)
        progress = read_progress(lines) or None
        if not phase:
            for line in reversed(lines):
                candidate = _safe_line(line)
                if candidate in {"training", "saving", "sampling", "loading_model", "caching_latents", "caching_text_encoder"}:
                    phase = candidate
                    break
    else:
        phase = meta.get("caption_phase")
        if phase == "pending" and status == "running":
            status = "queued"
        if phase == "cancelling" and status == "running":
            status = "cancelling"
        if meta.get("caption_total", 0) > 0:
            progress = {"current": meta["caption_current"], "total": meta["caption_total"]}
    if status == "failed" and meta.get("interrupted"):
        status = "interrupted"
    cancellable = status == "queued" or (
        status == "running" and (not training or getattr(task, "process", None) is not None))
    kind = {"kohya_install": "installation", "agent_moss_download": "download"}.get(meta.get("kind"))
    if kind:
        cancellable = False
    if cancellable and meta.get("agent_plan_id"):
        from mikazuki.agent_submissions import taken_over
        cancellable = not taken_over(meta["client_id"], meta["agent_plan_id"])
    return Job(
        instance_id=instance_id, job_id=task.task_id, native_id=task.task_id, client=meta["client"],
        kind=kind or ("training" if training else "caption"), state=status, held=bool(meta.get("held")),
        error={"code": "job_" + status} if status in ("failed", "interrupted") else None,
        cancellable=cancellable, phase=phase if isinstance(phase, str) and phase in _PHASES else None,
        progress=progress,
    )


def _safe_line(line):
    # Project known events only. stdout may contain arbitrary prompts, credentials and paths.
    text = line.lower()
    for marker, event in (
        ("out of memory", "out_of_memory"), ("traceback", "error"), ("error", "error"),
        ("warning", "warning"), ("steps:", "training"), ("saving", "saving"),
        ("sampling", "sampling"), ("cache latents", "caching_latents"), ("caching latents", "caching_latents"),
        ("caching text encoder", "caching_text_encoder"), ("cache text encoder", "caching_text_encoder"),
        ("loading model", "loading_model"), ("terminated", "cancelled"),
    ):
        if marker in text:
            return event
    if text.startswith("caption "):
        phase = text[8:].partition(":")[0]
        if phase in _PHASES:
            return phase
    return "redacted"


def build_router(require_scope, instance_id: str) -> APIRouter:
    router = APIRouter(prefix="/agent/jobs", tags=["agent"])
    read = require_scope("jobs.read")
    cancel = require_scope("jobs.cancel")

    def extra(name, model, scope="jobs.read"):
        return {"agent_tool": name, "agent_scope": scope, "agent_output": model.schema()}

    @router.get("", openapi_extra=extra("list_jobs", Jobs))
    def list_jobs(principal=Depends(read)) -> Jobs:
        tasks = tm.tasks.copy()
        return Jobs(instance_id=instance_id, jobs=[
            _project(task, instance_id) for task in tasks.values() if _visible(task, principal)
        ])

    @router.get("/{job_id}", openapi_extra=extra("get_job", Job))
    def get_job(job_id: str, principal=Depends(read)) -> Job:
        return _project(_lookup(job_id, principal), instance_id)

    @router.get("/{job_id}/logs", openapi_extra=extra("get_job_logs", LogPage))
    def get_job_logs(job_id: str, principal=Depends(read),
                     cursor: str = Query("", regex=r"^(?:(?:empty|[0-9a-f]{32}):[0-9]{1,18})?$"),
                     limit: int = Query(80, ge=1, le=200)) -> LogPage:
        _lookup(job_id, principal)
        lines, next_cursor, reset, more = hub.log_page(job_id, cursor, limit)
        return LogPage(instance_id=instance_id, job_id=job_id, lines=[_safe_line(line) for line in lines],
                       next_cursor=next_cursor, reset=reset, has_more=more)

    @router.post("/{job_id}/cancel", openapi_extra=extra("cancel_job", Job, "jobs.cancel"))
    def cancel_job(job_id: str, principal=Depends(cancel)) -> Job:
        task = _lookup(job_id, principal)
        job = _project(task, instance_id)
        if job.cancellable:
            tm.terminate_task(task.task_id)
            return _project(task, instance_id)
        if job.state == "running":
            raise HTTPException(409, "job_starting")
        return job

    return router
