from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from mikazuki import agent_jobs, train_log_hub
from mikazuki.agent_job_origin import agent_job_origin
from mikazuki.tagger.task_bridge import CaptionTaskBridge
from mikazuki.tasks import LANE_MAINTENANCE, TaskManager, TaskStatus
from mikazuki.train_log_hub import hub

BASE = "/api/agent/jobs"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    manager = TaskManager(persist_path=tmp_path / "queue.json")
    monkeypatch.setattr(agent_jobs, "tm", manager)
    client = SimpleNamespace(client_id="pair-1", client="Codex", scopes={"jobs.read", "jobs.cancel"})

    def require(scope):
        def check():
            if scope not in client.scopes:
                raise HTTPException(403)
            return client
        return check

    app = FastAPI()
    app.include_router(agent_jobs.build_router(require, "local"), prefix="/api")
    with TestClient(app) as api:
        yield manager, client, api
    for task_id in manager.tasks:
        hub.drop_task(task_id)


def test_visibility_and_permissions(setup):
    manager, client, api = setup
    manual = manager.create_task([], {})
    with agent_job_origin(client):
        own = manager.create_task(["private-command"], {"TOKEN": "private-token"})
        other_lane = manager.create_task([], {}, lane=LANE_MAINTENANCE)
    with agent_job_origin(SimpleNamespace(client_id="pair-2", client="Codex")):
        other = manager.create_task([], {})
    assert [j["job_id"] for j in api.get(BASE).json()["jobs"]] == [own.task_id]
    for job_id in ("missing", other.task_id, manual.task_id, other_lane.task_id):
        path = f"{BASE}/{job_id}"
        for response in (api.get(path), api.get(path + "/logs"), api.post(path + "/cancel")):
            assert response.status_code == 404 and response.json()["detail"] == "job_not_found"
    client.scopes.remove("jobs.cancel")
    assert api.post(f"{BASE}/{own.task_id}/cancel").status_code == 403
    assert own.status == TaskStatus.CREATED
    client.scopes.clear()
    assert api.get(BASE).status_code == 403
    assert api.get(f"{BASE}/{own.task_id}/logs").status_code == 403


def test_training_reconnect_and_cancel(setup, tmp_path, monkeypatch):
    manager, client, api = setup
    with agent_job_origin(client):
        first = manager.create_task(["private"], {})
        first.status = TaskStatus.RUNNING
        second = manager.create_task(["private"], {})
    running = f"{BASE}/{first.task_id}"
    queued = f"{BASE}/{second.task_id}"
    job = api.get(running).json()
    assert job["state"] == "running" and job["phase"] is None and job["progress"] is None
    assert job["actor"] == "agent" and job["instance_id"] == "local" and job["client"] == "Codex"
    assert job["native_id"] == job["job_id"] == first.task_id and job["schema_version"] == 1
    assert not job["cancellable"] and api.post(running + "/cancel").status_code == 409
    hub.append_event(first.task_id, {"phase": "training", "message": "private"})
    hub.append_event(first.task_id, {"phase": "private"})
    hub.append_line(first.task_id, "steps: 25%|== | 1/4 private")
    response = api.get(running)
    assert response.json()["progress"] == {"step": 1, "total_steps": 4, "percent": 25}
    assert response.json()["phase"] == "training" and "private" not in response.text
    manager._persist()
    restored = TaskManager(persist_path=tmp_path / "queue.json")
    restored.restore_queue()
    monkeypatch.setattr(agent_jobs, "tm", restored)
    assert api.get(running).json()["state"] == "interrupted"
    assert api.get(queued).json()["held"] and api.get(queued).json()["state"] == "queued"
    for _ in range(2):
        result = api.post(queued + "/cancel").json()
        assert result["state"] == "cancelled" and not result["cancellable"]


@pytest.mark.parametrize("status,expected", [(TaskStatus.FINISHED, "succeeded"), (TaskStatus.FAILED, "failed")])
def test_terminal_training(setup, status, expected):
    manager, client, api = setup
    with agent_job_origin(client):
        task = manager.create_task([], {})
    task.status = status
    result = api.post(f"{BASE}/{task.task_id}/cancel").json()
    assert result["state"] == expected and not result["cancellable"]


@pytest.mark.parametrize("confirm", [True, False])
def test_caption_cancel_and_reconnect(setup, tmp_path, monkeypatch, confirm):
    manager, client, api = setup
    bridge = CaptionTaskBridge(tmp_path, manager)
    job_id = str(uuid4())
    path = f"{BASE}/{job_id}"
    state = dict(job_id=job_id, phase="captioning", current=1, total=3, succeeded=1, failed=0, updated_at=1)

    def update(phase):
        state["phase"] = phase
        bridge.update(state, {"_task_archive": archive})

    with agent_job_origin(client):
        archive = bridge.prepare(state, {}, ["private.jpg"], lambda: update("cancelling"))
    assert api.get(path).json()["progress"] == {"current": 1, "total": 3}
    assert api.post(path + "/cancel").json()["state"] == "cancelling"
    assert not api.post(path + "/cancel").json()["cancellable"]
    if confirm:
        update("cancelled")
    restored = TaskManager()
    CaptionTaskBridge(tmp_path, restored).restore(None)
    monkeypatch.setattr(agent_jobs, "tm", restored)
    job = api.get(path).json()
    assert job["kind"] == "caption" and job["state"] == ("cancelled" if confirm else "interrupted")
    assert "private" not in api.get(path + "/logs").text


def test_running_training_waits_for_exit(setup, monkeypatch):
    manager, client, api = setup
    with agent_job_origin(client):
        task = manager.create_task([], {})
    task.status = TaskStatus.RUNNING
    task.process = SimpleNamespace(pid=123, poll=lambda: None)
    calls = []
    monkeypatch.setattr("mikazuki.tasks.kill_proc_tree", lambda pid, parent: calls.append(pid))
    path = f"{BASE}/{task.task_id}"
    hub.append_line(task.task_id, "caching latents private")
    assert api.get(path).json()["phase"] == "caching_latents"
    assert api.get(path).json()["progress"] is None
    for _ in range(2):
        assert api.post(path + "/cancel").json()["state"] == "cancelling"
    assert calls == [123]
    task.process.poll = lambda: -9
    assert api.get(path).json()["state"] == "cancelled"


def test_log_pages_no_raw_output(setup, monkeypatch):
    manager, client, api = setup
    with agent_job_origin(client):
        task = manager.create_task([], {})
    monkeypatch.setattr(train_log_hub, "_MAX_LINES", 2)
    job_id = task.task_id
    path = f"{BASE}/{job_id}/logs"
    hub.start_task(job_id)
    hub.append_line(job_id, "TOKEN=private")
    hub.append_line(job_id, "error private.png")
    first = api.get(path, params={"limit": 1}).json()
    assert first["has_more"] and first["lines"] == ["redacted"]
    query = {"cursor": first["next_cursor"]}
    second = api.get(path, params=query).json()
    assert not second["reset"] and second["lines"] == ["error"]
    assert api.get(path, params={"cursor": second["next_cursor"]}).json()["lines"] == []
    for _ in range(2):
        hub.append_line(job_id, "warning: private")
    page = api.get(path, params=query).json()
    assert page["reset"] and page["lines"] == ["warning", "warning"]
    hub.start_task(job_id)
    assert api.get(path, params=query).json()["reset"]
    assert api.get(path, params={"cursor": "bad"}).status_code == 422
    assert api.get(path, params={"limit": 201}).status_code == 422
