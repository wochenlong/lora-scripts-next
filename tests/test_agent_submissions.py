"""Offline integration of authenticated requests, durable receipts and task recovery."""
import asyncio
import os
import sys
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, HTTPException

from mikazuki import agent_access, agent_jobs, agent_submissions as sub
from mikazuki.tasks import TaskManager, TaskStatus

BASE = "/api/agent/submissions"
BODY = dict(plan_id="a" * 64, call_id="run_01")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(agent_access, "_ROOT", tmp_path / "grants")
    server = SimpleNamespace(launches=[])

    def restart():
        server.manager = TaskManager(persist_path=tmp_path / "queue.json")
        monkeypatch.setattr(sub, "tm", server.manager)
        monkeypatch.setattr(agent_jobs, "tm", server.manager)
        server.manager.restore_queue()

    def execute(principal, plan):
        time.sleep(0.04)
        task = server.manager.create_task(["dummy"], {})
        server.launches.append(task.task_id)
        task.status = TaskStatus.RUNNING
        server.manager._persist()
        return task.task_id

    def client(*scopes):
        grant = agent_access.pair("codex", list(scopes), [str(tmp_path)])
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 10000))
        return httpx.AsyncClient(transport=transport, base_url="http://localhost:28000",
                                 headers={"Authorization": "Bearer " + grant["token"]}), grant["client_id"]

    app = FastAPI()
    app.include_router(sub.router, prefix="/api")
    app.include_router(agent_jobs.build_router(agent_access.require_scope, agent_access.INSTANCE_ID), prefix="/api")
    server.client = client
    server.restart = restart
    server.execute_plan = execute
    server.revalidate_plan = lambda principal, plan: {"plan_id": plan}
    monkeypatch.setitem(sys.modules, "mikazuki.agent_plan", server)
    restart()
    return server


@pytest.mark.anyio
async def test_busy_before_launch_allows_same_call(env):
    api, _ = env.client("training.start", "jobs.read")
    original = env.execute_plan
    def busy(*args):
        raise sub.AdmissionBusy(409, {"code": "DATASET_IN_USE"})
    async with api:
        env.execute_plan = busy
        assert (await api.post(BASE, json=BODY)).status_code == 409
        env.execute_plan = original
        assert (await api.post(BASE, json=BODY)).is_success
        assert len(env.launches) == 1


@pytest.mark.anyio
async def test_real_worker_only_launches_one_local_process(env, tmp_path):
    api, _ = env.client("training.start", "jobs.read")
    marker = tmp_path / "launches"

    def execute(principal, plan):
        command = [sys.executable, "-I", "-c", "open('launches', 'ab').write(b'1')"]
        task = env.manager.create_task(command, dict(os.environ), cwd=tmp_path)
        env.manager.submit(task)
        return task.task_id

    env.execute_plan = execute
    async with api:
        results = await asyncio.gather(*(api.post(BASE, json=BODY) for _ in range(4)))
        assert len({resp.json()["job_id"] for resp in results}) == 1
        for _ in range(200):
            if (await api.get(BASE + "/run_01")).json()["state"] == "succeeded":
                break
            await asyncio.sleep(0.05)
        else:
            pytest.fail("worker did not finish")
        assert len(env.manager.tasks) == 1
        assert marker.read_bytes() == b"1"


@pytest.mark.anyio
async def test_concurrency_response_lost_restart_and_purge(env):
    api, owner = env.client("training.start", "jobs.read")
    async with api:
        first, second = await asyncio.gather(api.post(BASE, json=BODY), api.post(BASE, json=BODY))
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json()
        receipt = first.json()
        assert env.launches == [receipt["job_id"]] == [receipt["native_id"]]
        assert receipt["job"]["state"] == "running"
        env.restart()
        recovered = (await api.get(BASE + "/run_01")).json()
        assert recovered["job_id"] == receipt["job_id"]
        assert recovered["state"] == "interrupted"
        assert recovered["recovery"] == "verify_manually"
        assert recovered["resume_supported"] is False
        assert (await api.post(BASE, json=BODY)).json() == recovered
        env.manager.purge_tasks()
        purged = (await api.post(BASE, json=BODY)).json()
        assert purged["state"] == "unavailable"
        assert len(env.launches) == 1


@pytest.mark.anyio
async def test_distinct_clients_and_digest_mismatch(env):
    api, owner = env.client("training.start")
    other, _ = env.client("training.start")
    denied, _ = env.client("jobs.read")
    async with api, other, denied:
        assert (await denied.post(BASE, json=BODY)).status_code == 403
        assert (await api.post(BASE, json=dict(BODY, override=True))).status_code == 422
        assert (await api.post(BASE, json=BODY)).json()["job"] is None
        assert (await other.get(BASE + "/run_01")).status_code == 404
        different = dict(BODY, plan_id="b" * 64)
        response = await api.post(BASE, json=different)
        assert response.status_code == 409 and response.json()["detail"]["code"] == "IDEMPOTENCY_CONFLICT"
        assert (await api.post(BASE, json=dict(BODY, call_id="run_02"))).status_code == 409
        assert (await other.post(BASE, json=different)).status_code == 200
        agent_access.revoke(owner)
        assert (await api.post(BASE, json=BODY)).status_code == 401
        assert len(env.launches) == 2


@pytest.mark.anyio
async def test_stale_and_takeover(env):
    api, owner = env.client("training.start", "jobs.read", "jobs.cancel")
    async with api:
        sub.takeover_plan(owner, "b" * 64)
        assert (await api.post(BASE, json=dict(BODY, plan_id="b" * 64))).status_code == 409
        result = (await api.post(BASE, json=BODY)).json()
        task = env.manager.tasks[result["job_id"]]
        task.status = TaskStatus.QUEUED
        sub.takeover_plan(owner, BODY["plan_id"])
        assert (await api.post(BASE, json=BODY)).status_code == 409
        response = await api.post("/api/agent/jobs/" + task.task_id + "/cancel")
        assert response.json()["cancellable"] is False
        assert task.status == TaskStatus.QUEUED
        assert len(env.launches) == 1


@pytest.mark.anyio
async def test_queue_recovers_crash_between_dispatch_and_receipt(env):
    api, _ = env.client("training.start", "jobs.read")
    execute = env.execute_plan

    def lost(principal, plan):
        execute(principal, plan)
        raise TimeoutError

    env.execute_plan = lost
    async with api:
        with pytest.raises(TimeoutError):
            await api.post(BASE, json=BODY)
        env.restart()
        response = await api.post(BASE, json=BODY)
        assert response.status_code == 200
        assert env.launches == [response.json()["job_id"]]


@pytest.mark.anyio
async def test_ambiguous_admission_fails_closed(env):
    api, _ = env.client("training.start")
    calls = []

    def crash(*args):
        calls.append(1)
        raise TimeoutError

    env.execute_plan = crash
    async with api:
        with pytest.raises(TimeoutError):
            await api.post(BASE, json=BODY)
        env.restart()
        response = await api.post(BASE, json=BODY)
        assert response.json()["detail"]["code"] == "SUBMISSION_UNCONFIRMED"
        assert calls == [1]


@pytest.mark.anyio
async def test_failed_job_does_not_trigger_global_retries(env):
    api, _ = env.client("training.start", "jobs.read")
    async with api:
        receipt = (await api.post(BASE, json=BODY)).json()
        task = env.manager.tasks[receipt["job_id"]]
        task.status = TaskStatus.FAILED
        task.process = object()
        env.manager._auto_retry_max = 3
        env.manager._maybe_auto_requeue(task, 1)
        assert len(env.manager.tasks) == 1
        response = (await api.get(BASE + "/run_01")).json()
        assert response["recovery"] == "new_plan_from_scratch"
        assert not response["resume_supported"]


@pytest.mark.anyio
async def test_revalidate_and_check_revocation_after_expensive_preflight(env):
    api, owner = env.client("training.start")

    def stale(*args):
        raise HTTPException(409, detail={"code": "PLAN_STALE"})

    async with api:
        env.revalidate_plan = stale
        assert (await api.post(BASE, json=BODY)).status_code == 409
        env.revalidate_plan = lambda *_: agent_access.revoke(owner)
        assert (await api.post(BASE, json=BODY)).status_code == 401
        assert not env.launches
