"""Same-user local dataset leases shared by independent trainer worktrees.

SQLite serializes admission only. No transaction spans a file operation, a
training run or an await. A lease outlives its server if its launcher is alive.
"""
import json
import os
import sqlite3
import uuid
from contextlib import closing, contextmanager
from pathlib import Path

import psutil
from fastapi import HTTPException

from mikazuki.instance_identity import INSTANCE_ID


def registry_path():
    return Path.home() / ".next-trainer" / "dataset-leases.sqlite3"


def _identity(pid):
    return pid, psutil.Process(pid).create_time()


def _alive(pid, birth):
    if pid is None:
        return False
    try:
        proc = psutil.Process(pid)
        return proc.create_time() == birth and proc.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False
    except psutil.AccessDenied:
        return True  # no evidence of exit


def overlaps(a, b):
    return a.is_relative_to(b) or b.is_relative_to(a)


@contextmanager
def _transaction():
    file = registry_path()
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(file)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS leases (
            token TEXT PRIMARY KEY, instance TEXT, task TEXT, paths TEXT,
            pid INTEGER, birth REAL, launcher INTEGER, started REAL
        )""")
        yield db


def _live(db):
    for token, instance, task, paths, pid, birth, child, started in db.execute(
        "SELECT * FROM leases"
    ).fetchall():
        if _alive(pid, birth) or _alive(child, started):
            yield instance, task, tuple(Path(p) for p in json.loads(paths))
        else:
            db.execute("DELETE FROM leases WHERE token=?", (token,))


def active():
    with _transaction() as db:
        return list(_live(db))


class DatasetBusy(HTTPException):
    def __init__(self, instance, task):
        super().__init__(status_code=409, detail={
            "code": "DATASET_IN_USE", "message": "数据集已锁定",
            "instance_id": instance, "task_id": task,
        })


def acquire(paths, task_id=None):
    """Shared training, exclusive mutations. A null task denotes a writer."""
    paths = {Path(p).resolve() for p in paths}
    if not paths:
        return None
    pid, birth = _identity(os.getpid())
    token = uuid.uuid4().hex
    with _transaction() as db:
        for owner, task, held in _live(db):
            if task is not None and task_id is not None:
                continue
            if any(overlaps(a, b) for a in paths for b in held):
                raise DatasetBusy(owner, task)
        db.execute("INSERT INTO leases VALUES (?,?,?,?,?,?,NULL,NULL)", (
            token, INSTANCE_ID, task_id, json.dumps(list(map(str, paths))), pid, birth,
        ))
    return token


def track(token, pid):
    try:
        child = _identity(pid)
    except psutil.NoSuchProcess:
        return  # short-lived process already exited
    with _transaction() as db:
        db.execute("UPDATE leases SET launcher=?, started=? WHERE token=?", (*child, token))


def release(token):
    with _transaction() as db:
        # Removing the backend as owner must never unlock a live launcher.
        db.execute("UPDATE leases SET pid=NULL, birth=NULL WHERE token=?", (token,))
        db.execute("DELETE FROM leases WHERE token=? AND launcher IS NULL", (token,))


@contextmanager
def writing(*paths):
    token = acquire(paths)
    try:
        yield
    finally:
        if token:
            release(token)
