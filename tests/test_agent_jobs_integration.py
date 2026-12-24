"""Real grants and production router, isolated queue and no worker launch."""
import httpx
import pytest
from fastapi import Depends, FastAPI

from mikazuki import agent_access as access, agent_jobs
from mikazuki.agent_job_origin import agent_job_origin
from mikazuki.app.api import router
from mikazuki.tasks import TaskManager
from mikazuki.train_log_hub import hub


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_real_application_job_errors(tmp_path, monkeypatch):
    from mikazuki.app.application import app

    monkeypatch.setattr(access, "_ROOT", tmp_path / "grants")
    grant = access.pair("codex", ["jobs.read"])
    headers = {"Authorization": "Bearer " + grant["token"]}
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12000))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost:28000") as api:
        path = "/api/agent/jobs/no-such-job"
        assert (await api.get(path)).status_code == 401
        response = await api.get(path, headers=headers)
        assert response.status_code == 404
        assert response.json()["detail"] == "job_not_found"
        assert "no-store" in response.headers["cache-control"]


@pytest.mark.anyio
async def test_scoped_discovery_and_job_control(tmp_path, monkeypatch):
    monkeypatch.setattr(access, "_ROOT", tmp_path / "grants")
    manager = TaskManager(persist_path=tmp_path / "queue.json")
    monkeypatch.setattr(agent_jobs, "tm", manager)
    app = FastAPI()
    app.include_router(router, prefix="/api")

    # Stand-in for a future submission tool. Never mounted in the trainer.
    @app.post("/fixture")
    def seed(principal=Depends(access.require_scope("jobs.read"))):
        with agent_job_origin(principal):
            return manager.create_task([], {}).task_id

    def grant(*scopes):
        return {"Authorization": "Bearer " + access.pair("codex", scopes)["token"]}

    owner = grant("jobs.read", "jobs.cancel")
    reader = grant("jobs.read")
    base = "/api/agent"
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12000))
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost:28000") as api:
        job_id = (await api.post("/fixture", headers=owner)).json()
        path = base + "/jobs/" + job_id
        try:
            caps = (await api.get(base + "/capabilities", headers=owner)).json()
            tools = {tool["id"]: tool for tool in caps["tools"]}
            assert set(tools) == {"list_jobs", "get_job", "get_job_logs", "cancel_job",
                                  "training_history", "diagnose_job"}
            assert tools["cancel_job"]["path"] == base + "/jobs/{job_id}/cancel"
            schema = tools["get_job_logs"]["input_schema"]
            assert schema["required"] == ["job_id"]
            assert schema["properties"]["limit"]["maximum"] == 200
            assert (await api.get(path, headers=owner)).json()["state"] == "queued"
            assert (await api.get(path + "/logs?limit=201", headers=owner)).status_code == 422
            assert (await api.get(path + "/logs", headers=owner)).json()["lines"] == []
            assert (await api.get(path, headers=reader)).status_code == 404
            assert (await api.post(path + "/cancel", headers=reader)).status_code == 403
            assert (await api.post(path + "/cancel", headers=owner)).json()["state"] == "cancelled"
            access.revoke(caps["client_id"])
            assert (await api.get(path, headers=owner)).status_code == 401
        finally:
            hub.drop_task(job_id)
