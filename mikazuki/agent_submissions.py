"""One launch per verified plan. Ambiguous delivery must never launch again."""
import hashlib
import sqlite3
from contextlib import closing, contextmanager
from threading import Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, constr

from mikazuki import agent_access as access
from mikazuki.agent_job_origin import agent_job_origin
from mikazuki.agent_jobs import Job, _project, _visible
from mikazuki.tasks import tm


class AdmissionBusy(HTTPException):
    """Only raised before any launch or file creation."""


router = APIRouter(prefix="/agent", tags=["external-agent"])
_SCOPE = "training.start"
_CALL = r"^[A-Za-z0-9_-]{1,128}\Z"
# Bound lock memory, even if a client generates unbounded unique call IDs.
_locks = tuple(Lock() for _ in range(64))


class Submission(BaseModel):
    plan_id: constr(strict=True, regex=r"^[0-9a-f]{64}\Z")
    call_id: constr(strict=True, regex=_CALL)

    class Config:
        extra = "forbid"

    def digest(self):
        # Only the immutable, versioned plan ID determines execution.
        return hashlib.sha256(("submit:v1:" + self.plan_id).encode()).hexdigest()


class Receipt(BaseModel):
    instance_id: str
    plan_id: str
    call_id: str
    job_id: str
    native_id: str
    state: str
    job: Job | None
    recovery: Literal["none", "new_plan_from_scratch", "verify_manually"] = "none"
    resume_supported: Literal[False] = False


def _extra(tool):
    extra = dict(agent_scope=_SCOPE, agent_tool=tool, agent_output=Receipt.schema())
    if tool == "submit_training":
        extra["agent_input"] = Submission.schema()
    return extra


def _error(code, status=409):
    return HTTPException(status, detail={"code": code})


@contextmanager
def _db():
    # The grant directory is private per OS user and installation.
    access._safe_root(access._ROOT)
    path = access._ROOT / "submissions.sqlite3"
    if path.is_symlink():
        raise _error("SUBMISSION_STORE_UNAVAILABLE", 503)
    try:
        with closing(sqlite3.connect(path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE IF NOT EXISTS submissions (
                owner TEXT, call_id TEXT, digest TEXT, plan_id TEXT, job_id TEXT,
                PRIMARY KEY(owner, call_id), UNIQUE(owner, plan_id))""")
            db.execute("""CREATE TABLE IF NOT EXISTS takeovers (
                owner TEXT, plan_id TEXT, PRIMARY KEY(owner, plan_id))""")
            yield db
    except sqlite3.Error as exc:
        raise _error("SUBMISSION_STORE_UNAVAILABLE", 503) from exc


def takeover_plan(client_id, plan_id):
    """Local operator hook. Not exposed to external clients."""
    with _db() as db:
        db.execute("INSERT OR IGNORE INTO takeovers VALUES (?,?)", (client_id, plan_id))


def _taken(db, owner, plan):
    return db.execute("SELECT 1 FROM takeovers WHERE owner=? AND plan_id=?", (owner, plan)).fetchone() is not None


def taken_over(client_id, plan_id):
    with _db() as db:
        return _taken(db, client_id, plan_id)


def _record(db, owner, call_id):
    return db.execute("SELECT * FROM submissions WHERE owner=? AND call_id=?", (owner, call_id)).fetchone()


def _receipt(principal, row):
    job_id = row["job_id"]
    task = tm.tasks.get(job_id)
    if not job_id:
        # Server stopped after admission but before recording the launch. The
        # durable queue carries the same unique plan ID. Never repeat execution.
        task = next((t for t in tm.tasks.copy().values() if _visible(t, principal)
                     and t.metadata.get("agent_plan_id") == row["plan_id"]), None)
        if not task:
            raise _error("SUBMISSION_UNCONFIRMED")
        job_id = task.task_id
        with _db() as db:
            db.execute("UPDATE submissions SET job_id=? WHERE owner=? AND call_id=? AND job_id IS NULL",
                       (job_id, principal.client_id, row["call_id"]))
    job = None
    state = "submitted"
    recovery = "none"
    if "jobs.read" in principal.scopes:
        if _visible(task, principal) and task.metadata.get("agent_plan_id") == row["plan_id"]:
            job = _project(task, access.INSTANCE_ID)
            state = job.state
            if state in ("failed", "cancelled"):
                recovery = "new_plan_from_scratch"
            elif state == "interrupted":
                recovery = "verify_manually"  # launcher may have outlived the server
        else:
            state, recovery = "unavailable", "verify_manually"
    return Receipt(instance_id=access.INSTANCE_ID, call_id=row["call_id"], plan_id=row["plan_id"],
                   job_id=job_id, native_id=job_id, state=state, job=job, recovery=recovery)


@router.get("/submissions/{call_id}", openapi_extra=_extra("get_submission"))
def get_submission(call_id: str = Path(..., regex=_CALL),
                   principal=Depends(access.require_scope(_SCOPE))) -> Receipt:
    with _db() as db:
        row = _record(db, principal.client_id, call_id)
    if not row:
        raise _error("SUBMISSION_NOT_FOUND", 404)
    return _receipt(principal, row)


def _existing(db, owner, body):
    row = _record(db, owner, body.call_id)
    if row and row["digest"] != body.digest():
        raise _error("IDEMPOTENCY_CONFLICT")
    if _taken(db, owner, body.plan_id):
        raise _error("PLAN_STALE")
    if not row and db.execute("SELECT 1 FROM submissions WHERE owner=? AND plan_id=?",
                              (owner, body.plan_id)).fetchone():
        raise _error("PLAN_ALREADY_SUBMITTED")
    return row


@router.post("/submissions", openapi_extra=_extra("submit_training"))
def submit_training(body: Submission, request: Request,
                    principal=Depends(access.require_scope(_SCOPE))) -> Receipt:
    from mikazuki.agent_plan import execute_plan, revalidate_plan

    owner = principal.client_id
    with _locks[hash((owner, body.call_id)) % len(_locks)]:
        # Replays don't need the source files or an unexpired plan.
        with _db() as db:
            row = _existing(db, owner, body)
        if row:
            return _receipt(principal, row)

        validated = revalidate_plan(principal, body.plan_id)
        with _db() as db:
            db.execute("BEGIN IMMEDIATE")
            row = _existing(db, owner, body)
            if not row:
                # Persist the fence *before* the first side effect. Never delete
                # it after a timeout, launch exception, purge or process crash.
                db.execute("INSERT INTO submissions VALUES (?,?,?,?,NULL)",
                           (owner, body.call_id, body.digest(), body.plan_id))
                db.commit()
                # Serialize operator takeover with admission only, never training.
                db.execute("BEGIN IMMEDIATE")
                if _taken(db, owner, body.plan_id) or access.authenticate(request) != principal:
                    raise _error("PLAN_STALE")
                with agent_job_origin(principal, plan_id=body.plan_id):
                    try:
                        job_id = execute_plan(principal, validated)
                    except AdmissionBusy:
                        db.execute("DELETE FROM submissions WHERE owner=? AND call_id=? AND job_id IS NULL",
                                   (owner, body.call_id))
                        db.commit()
                        raise
                if not isinstance(job_id, str) or not job_id:
                    raise _error("SUBMISSION_UNCONFIRMED")
                db.execute("UPDATE submissions SET job_id=? WHERE owner=? AND call_id=?",
                           (job_id, owner, body.call_id))
                row = _record(db, owner, body.call_id)
        return _receipt(principal, row)
