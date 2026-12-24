"""Resume only single-device snapshots copied into trusted storage by the local operator."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException
from pydantic import StrictStr, conint

from mikazuki import agent_access, agent_plan as plans, agent_submissions as submissions
from mikazuki.agent_operations import Body, fail, owned, record, tool
from mikazuki.tasks import TaskStatus

router = APIRouter(prefix="/agent", tags=["agent"])
_FILES = {"model.safetensors", "optimizer.bin", "scheduler.bin", "random_states_0.pkl", "train_state.json"}
_EXTRA = {"scaler.pt", "custom_checkpoint_0.pkl"}


def fingerprint(folder, step):
    agent_access._safe_root(folder)
    names = {f.name for f in folder.iterdir()}
    if not _FILES <= names or names - _FILES - _EXTRA:
        fail("INCOMPLETE_SNAPSHOT")
    hashes = {}
    for name in sorted(names):
        path = folder / name
        if not plans._regular(path)[0]:
            fail("INCOMPLETE_SNAPSHOT")
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
        hashes[name] = digest.hexdigest()
    if json.loads((folder / "train_state.json").read_text("utf8")).get("current_step") != step:
        fail("SNAPSHOT_STEP_MISMATCH")
    return plans._digest(hashes)


def approve(client_id, plan_id, step):
    """Local-only. Do not expose this trust decision over HTTP or MCP."""
    if not re.fullmatch("[a-f0-9]{32}", client_id) or step <= 0:
        fail("INVALID_OWNER")
    owner = SimpleNamespace(client_id=client_id)
    config = record(owner, plan_id)["config"]
    with submissions._db() as db:
        if not db.execute("SELECT 1 FROM submissions WHERE owner=? AND plan_id=? AND job_id IS NOT NULL",
                          (client_id, plan_id)).fetchone():
            fail("UNKNOWN_SUBMISSION")
    if not config.get("save_state") or step >= config["max_train_steps"]:
        fail("SNAPSHOT_NOT_RESUMABLE")
    folder = Path(config["output_dir"]) / f'{config["output_name"]}-step{step:08d}-state'
    expected = fingerprint(folder, step)
    vault = plans._storage(owner) / "approved"
    vault.mkdir(mode=0o700, exist_ok=True)
    agent_access._safe_root(vault)
    dest = vault / f"{plan_id}-{step}"
    if dest.exists():
        if fingerprint(dest, step) != expected:
            fail("SNAPSHOT_CHANGED")
        return
    with tempfile.TemporaryDirectory(dir=vault) as tmp:
        copy = Path(tmp) / "state"
        shutil.copytree(folder, copy, symlinks=True)
        if fingerprint(copy, step) != expected:
            fail("SNAPSHOT_CHANGED")
        copy.rename(dest)


class Resume(Body):
    job_id: StrictStr
    step: conint(strict=True, ge=1, le=100000)
    output_dir: StrictStr
    logging_dir: StrictStr


def bind_checkpoint(principal, prepared, checkpoint):
    principal.require("training.resume")
    principal.require("training.start")
    principal.require("jobs.read")
    task, source, previous = owned(principal, checkpoint["job_id"])
    step = checkpoint["step"]
    if (task.status not in (TaskStatus.FAILED, TaskStatus.TERMINATED, TaskStatus.FINISHED)
            or task.metadata.get("interrupted")
            or (getattr(task, "process", None) is not None and task.process.poll() is None)):
        fail("VERIFY_PREVIOUS_PROCESS")
    if (not previous["config"].get("save_state") or not 0 < step < prepared["estimated_steps"]
            or any(prepared[k] != previous.get(k) for k in ("dataset", "model_version", "engine_version"))):
        fail("SNAPSHOT_INCOMPATIBLE")
    folder = plans._storage(principal) / "approved" / f"{source}-{step}"
    try:
        digest = fingerprint(folder, step)
    except (ValueError, OSError, TypeError, AttributeError):
        fail("LOCAL_SNAPSHOT_APPROVAL_REQUIRED")
    if checkpoint.get("digest", digest) != digest:
        fail("SNAPSHOT_CHANGED")
    prepared["checkpoint"] = dict(checkpoint, digest=digest)
    return folder


@router.post("/training/resume", openapi_extra=tool("plan_resume", "training.resume", "training.start",
                                                    "jobs.read", "datasets.read", "datasets.write"))
def plan_resume(body: Resume, principal=Depends(agent_access.require_scope("training.resume"))):
    _, _, previous = owned(principal, body.job_id)
    config = dict(previous["config"], output_dir=body.output_dir, logging_dir=body.logging_dir)
    prepared = plans._build(principal, config)
    bind_checkpoint(principal, prepared, dict(job_id=body.job_id, step=body.step))
    result = plans.save_plan(principal, prepared, config)
    return dict(plan=result.dict(), resume_step=body.step, remaining_steps=result.estimated_steps - body.step)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Trust a local snapshot containing serialized training state.")
    parser.add_argument("client_id")
    parser.add_argument("plan_id")
    parser.add_argument("step", type=int)
    parser.add_argument("--trust-local-state", action="store_true", required=True)
    args = parser.parse_args()
    try:
        approve(args.client_id, args.plan_id, args.step)
    except (OSError, ValueError, HTTPException):
        parser.error("Cannot approve this snapshot. Check the owner, files and saved step.")
    print(json.dumps({"approved": True, "step": args.step}))
