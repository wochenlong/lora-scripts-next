"""Agent operations use the authenticated client and saved plans, never caller-supplied system paths."""
import base64
import io
import json
import math
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, StrictStr

from mikazuki import agent_access, agent_jobs as jobs, agent_plan as plans, agent_submissions as submissions
from mikazuki.agent_access import require_scope
from mikazuki.instance_identity import INSTANCE_ID
from mikazuki.tasks import LANE_COMPUTE
from mikazuki.utils.task_insights import read_loss_scalars

router = APIRouter(prefix="/agent", tags=["agent"])
READ = Depends(require_scope("jobs.read"))
TRAIN = Depends(require_scope("training.start"))
ART = Depends(require_scope("artifacts.read"))


class Body(BaseModel):
    class Config:
        extra = "forbid"


def tool(name, scope, *requires):
    return {"agent_tool": name, "agent_scope": scope, "agent_requires": list(requires),
            "agent_output": {"type": "object"}}


def fail(code, status=409):
    raise HTTPException(status, {"code": code})


def record(principal, key):
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        fail("PLAN_NOT_FOUND", 404)
    try:
        file = agent_access._safe_root(plans._storage(principal)) / key
        plans._regular(file)
        data = json.loads(file.read_text("utf8"))
        if not isinstance(data["config"], dict):
            raise ValueError
        return data
    except (OSError, ValueError, KeyError, TypeError):
        fail("PLAN_NOT_FOUND", 404)


def original(principal, key):
    principal.require("datasets.read")
    principal.require("datasets.write")
    if submissions.taken_over(principal.client_id, key):
        fail("PLAN_STALE")
    return record(principal, key)["config"]


@router.get("/configs/{plan_id}", openapi_extra=tool("get_plan_config", "training.start", "datasets.read", "datasets.write"))
def get_config(plan_id: str, principal=TRAIN):
    config = original(principal, plan_id)
    return {"plan_id": plan_id, "config": config, "checkpoint": record(principal, plan_id).get("checkpoint")}


class Revision(Body):
    plan_id: StrictStr
    changes: dict


@router.post("/configs/revise", openapi_extra=tool("revise_plan", "training.start", "datasets.read", "datasets.write"))
def revise(body: Revision, principal=TRAIN):
    saved = original(principal, body.plan_id)
    if record(principal, body.plan_id).get("checkpoint"):
        fail("USE_PLAN_RESUME")
    merged = {**saved, **body.changes}
    plan = plans.plan_training(plans.PlanRequest(config=merged), principal)
    return {"backup_id": body.plan_id, "plan": plan.dict(),
            "changed": sorted(k for k in body.changes if saved.get(k) != merged[k])}


@router.get("/history", openapi_extra=tool("training_history", "jobs.read"))
def history(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), principal=READ):
    with submissions._db() as db:
        rows = db.execute("SELECT * FROM submissions WHERE owner=? ORDER BY rowid DESC LIMIT ? OFFSET ?",
                          (principal.client_id, limit + 1, offset)).fetchall()
    result = []
    for row in rows[:limit]:
        task = jobs.tm.tasks.get(row["job_id"])
        state = "unavailable" if row["job_id"] else "unconfirmed"
        if jobs._visible(task, principal) and task.metadata.get("agent_plan_id") == row["plan_id"]:
            state = jobs._project(task, INSTANCE_ID).state
        result.append(dict(job_id=row["job_id"], call_id=row["call_id"], plan_id=row["plan_id"], state=state))
    return dict(instance_id=INSTANCE_ID, items=result, next_offset=offset + limit if len(rows) > limit else None)


@router.get("/jobs/{job_id}/diagnostics", openapi_extra=tool("diagnose_job", "jobs.read"))
def diagnose(job_id: str, principal=READ):
    task = jobs._lookup(job_id, principal)
    job = jobs._project(task, INSTANCE_ID)
    lines = jobs.hub.tail(job_id, 160) or task.metadata.get("last_log_lines", [])
    text = "\n".join(str(x) for x in lines).lower()
    findings = []
    for markers, code, action in (
        (("out of memory", "cuda oom"), "OUT_OF_MEMORY", "Reduce batch or resolution and dry-run again."),
        (("no space left", "disk full", "winerror 112"), "DISK_FULL", "Check output and cache free space."),
        (("filenotfounderror", "no such file"), "MISSING_FILE", "Recheck the model catalog and dataset."),
        (("modulenotfounderror", "importerror"), "DEPENDENCY_ERROR", "Check the selected engine environment."),
        (("permission denied", "permissionerror"), "ACCESS_DENIED", "Check the granted paths and file permissions."),
    ):
        if any(m in text for m in markers):
            findings.append(dict(code=code, action=action))
    return dict(job=job.dict(), findings=findings, events=[jobs._safe_line(str(x)) for x in lines[-20:]],
                returncode=task.metadata.get("returncode"))


def owned(principal, job_id):
    principal.require("jobs.read")
    task = jobs._lookup(job_id, principal)
    key = task.metadata.get("agent_plan_id")
    if not key or task.lane != LANE_COMPUTE or task.metadata.get("plan_id") != key:
        fail("TRAINING_JOB_REQUIRED", 422)
    if submissions.taken_over(principal.client_id, key):
        fail("PLAN_STALE")
    return task, key, record(principal, key)


def _inventory(principal, job_id):
    principal.require("artifacts.read")
    principal.require("datasets.read")
    task, key, data = owned(principal, job_id)
    config = data["config"]
    root = plans._directory(principal, Path(config["output_dir"]))
    name = re.escape(config["output_name"])
    weights, previews, paths = [], [], {}
    for path in sorted(root.glob("*.safetensors")):
        match = re.fullmatch(name + r"(?:-step(\d{8})|-(\d{6}))?\.safetensors", path.name)
        if match and plans._regular(path)[0]:
            step, epoch = match.groups()
            weights.append(dict(file=path.name, step=int(step) if step else None, epoch=int(epoch) if epoch else None,
                                final=not (step or epoch), bytes=path.stat().st_size))
    sample = root / "sample"
    if sample.exists():
        plans._directory(principal, sample)
        for path in sorted(sample.iterdir()):
            match = re.fullmatch(name + r"_(e?)(\d+)_(\d+)_(\d{14})(?:_(\d+))?\.png", path.name)
            if not match:
                continue
            size, modified = plans._regular(path)
            ident = plans._digest([job_id, path.name, size, modified])
            paths[ident] = path
            epoch, index, prompt, _, seed = match.groups()
            previews.append(dict(id=ident, step=None if epoch else int(index), epoch=int(index) if epoch else None,
                                 prompt_index=int(prompt), seed=int(seed) if seed else None))
    return task, key, config, weights, previews, paths


@router.get("/jobs/{job_id}/artifacts", openapi_extra=tool("get_artifacts", "artifacts.read", "jobs.read", "datasets.read"))
def artifacts(job_id: str, principal=ART):
    task, key, config, weights, previews, _ = _inventory(principal, job_id)
    log = plans._directory(principal, Path(config["logging_dir"]))
    for path in log.rglob("*"):
        if path.is_dir():
            plans._directory(principal, path)
        else:
            plans._regular(path)
    file = plans._storage(principal) / (key + ".toml")
    try:
        plans._regular(file)
        effective = plans.toml.load(str(file))
    except (OSError, ValueError):
        fail("CONFIG_UNAVAILABLE")
    if any(Path(effective[k]) != Path(config[k]) for k in ("output_dir", "logging_dir")):
        fail("ARTIFACT_PATH_CHANGED")
    metrics = read_loss_scalars(dict(task.metadata, config_path=str(file)))
    metrics = {k: [v for v in values if math.isfinite(v["value"])] for k, values in metrics.items()}
    return dict(job_id=job_id, plan_id=key, config=config, metrics=metrics, weights=weights, previews=previews,
                evaluation="awaiting_visual_review", baseline_available=any(p["step"] == 0 for p in previews))


@router.get("/jobs/{job_id}/previews/{preview_id}",
            openapi_extra=tool("read_preview", "images.send", "jobs.read", "artifacts.read", "datasets.read"))
def preview(job_id: str, preview_id: str, principal=Depends(require_scope("images.send"))):
    from PIL import Image
    path = _inventory(principal, job_id)[-1].get(preview_id)
    if not path:
        fail("PREVIEW_NOT_FOUND", 404)
    if plans._regular(path)[0] > 32 * 1024 * 1024:
        fail("PREVIEW_TOO_LARGE", 413)
    with Image.open(path, formats=["PNG"]) as image:
        if image.width * image.height > 16777216:
            fail("PREVIEW_TOO_LARGE", 413)
        image.thumbnail((1024, 1024))
        out = io.BytesIO()
        image.convert("RGB").save(out, format="PNG")
    return {"preview_id": preview_id, "mime": "image/png", "data": base64.b64encode(out.getvalue()).decode()}


class Review(Body):
    job_id: StrictStr
    scores: dict


@router.post("/comparison", openapi_extra=tool("compare_weights", "artifacts.read", "jobs.read", "datasets.read"))
def compare(body: Review, principal=ART):
    from mikazuki.agent_metrics.artifacts import recommend_artifacts
    task, _, cfg, weights, previews, _ = _inventory(principal, body.job_id)
    pending = {"state": "awaiting_evidence", "topK": [], "userDecisionRequired": True}
    if jobs._project(task, INSTANCE_ID).state != "succeeded" or cfg["max_train_steps"] <= 2:
        return pending
    matched = {}
    for p in previews:
        if p["step"] is not None and p["seed"] == cfg.get("seed", 42) and p["prompt_index"] == 0:
            if p["step"] in matched:
                return pending
            matched[p["step"]] = p["id"]
    def score(step):
        item = body.scores.get(matched.get(step))
        if not isinstance(item, dict) or set(item) != {"quality", "overfitRisk"}:
            return None
        if any(type(x) not in (float, int) or not 0 <= x <= 1 for x in item.values()):
            fail("BAD_SCORE", 422)
        return item
    base = score(0)
    if not base:
        return pending
    candidates = []
    for w in weights:
        if not w["step"]:
            continue
        metrics = score(w["step"])
        if not metrics:
            return pending
        if metrics["quality"] > base["quality"]:
            candidates.append(dict(artifactId=w["file"], step=w["step"], metrics=metrics))
    if len(candidates) < 2:
        return pending
    result = recommend_artifacts(candidates, weights={"quality": 0.7, "overfitRisk": 0.3,
                                                     "stability": 0, "efficiency": 0})
    return dict(result, evidence="client_visual_scores", baseline=base)
