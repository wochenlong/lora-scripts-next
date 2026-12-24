import subprocess
import sys
import time

import pytest
import toml
from fastapi import HTTPException
from fastapi.testclient import TestClient

from mikazuki.app.application import app
from mikazuki.app.config import app_config
from mikazuki.datasets import leases
from mikazuki.tasks import TaskManager, TaskStatus
from mikazuki.user_data import UserDataStore


@pytest.fixture
def dataset(tmp_path, monkeypatch):
    root = tmp_path / "datasets"
    busy = root / "busy"
    (busy / "sub").mkdir(parents=True)
    (busy / "sub" / "a.png").write_bytes(b"png")
    monkeypatch.setitem(app_config._stored, "datasets_root", str(root))
    monkeypatch.setattr(leases, "registry_path", lambda: tmp_path / "leases.sqlite3")
    monkeypatch.setattr(UserDataStore, "archive_task", lambda *args: {})
    (tmp_path / "config.toml").write_text(toml.dumps({
        "train_data_dir": str(busy / "sub"),
    }), encoding="utf-8")
    return busy


def test_other_backend_and_crash_recovery(dataset):
    script = """
import sys
from pathlib import Path
from mikazuki.datasets import leases
from mikazuki.tasks import TaskManager
from mikazuki.user_data import UserDataStore
leases.registry_path = lambda: Path(sys.argv[1])
UserDataStore.archive_task = lambda *args: {}
task = TaskManager().create_task([sys.executable, '-c', 'import sys; sys.stdin.read()'],
    None, task_id='training', metadata={'config_path':sys.argv[2]})
task.execute()
print('ready', flush=True)
task.wait()
"""
    with subprocess.Popen([sys.executable, "-c", script, str(leases.registry_path()),
                           str(dataset.parents[1] / "config.toml")],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as backend:
        try:
            while (line := backend.stdout.readline()) and line.strip() != "ready":
                pass
            assert line
            client = TestClient(app)
            url = "/api/datasets/busy"
            assert client.get(url + "/contents").json()["data"]["in_use"]
            for response in [
                client.post(url + "/rename", json={"name": "other"}),
                client.request("DELETE", url + "/files", json={"paths": ["sub/a.png"]}),
                client.delete(url),
            ]:
                assert response.status_code == 409
                detail = response.json()["detail"]
                assert set(detail) == {"code", "message", "task_id", "instance_id"}
                assert str(dataset) not in detail["message"]
                from mikazuki.instance_identity import INSTANCE_ID
                assert detail["task_id"] == "training" and detail["instance_id"] == INSTANCE_ID
            assert (dataset / "sub" / "a.png").read_bytes() == b"png"
            backend.kill()
            backend.wait(timeout=10)
            # The launcher still owns the dataset even if its API process died.
            assert client.delete(url).status_code == 409
        finally:
            backend.stdin.close()
            if backend.poll() is None:
                backend.kill()
    deadline = time.monotonic() + 10
    while leases.active() and time.monotonic() < deadline:
        time.sleep(.05)
    assert client.delete(url).status_code == 200


def test_aliases_ancestors_and_exclusive_mutation(dataset):
    token = leases.acquire([dataset / "sub" / ".."], "task")
    for path in (dataset.parent, dataset, dataset / "sub"):
        with pytest.raises(HTTPException) as exc:
            with leases.writing(path):
                pytest.fail("overlapping write")
        assert exc.value.status_code == 409
    with leases.writing(dataset.parent / "busy2"):
        pass
    leases.release(token)
    with leases.writing(dataset):
        with pytest.raises(HTTPException):
            leases.acquire([dataset / "sub"], "another")
    assert not leases.active()


@pytest.mark.parametrize("command,status", [
    ([sys.executable, "-c", "pass"], TaskStatus.FINISHED),
    ([sys.executable, "-c", "exit(1)"], TaskStatus.FAILED),
    (["missing-lease-test-executable"], TaskStatus.FAILED),
])
def test_queue_cancel_and_terminal_release(dataset, command, status):
    manager = TaskManager()
    manager._auto_retry_max = 0
    metadata = {"config_path": str(dataset.parents[1] / "config.toml")}
    first = manager.create_task(command, None, metadata)
    manager._compute_queue.append(first.task_id)
    second = manager.create_task(command, None, metadata)
    assert second.status == TaskStatus.QUEUED
    assert len(leases.active()) == 2
    manager.terminate_task(second.task_id)
    manager._run_compute_task(second)
    assert second.status == TaskStatus.TERMINATED
    assert len(leases.active()) == 1
    manager._run_compute_task(first)
    assert first.status == status
    assert not leases.active()


def test_restored_queue_protects_before_resume(dataset, tmp_path):
    queue = tmp_path / "queue.json"
    manager = TaskManager(persist_path=queue)
    metadata = {"config_path": str(tmp_path / "config.toml")}
    task = manager.create_task([sys.executable, "-c", "pass"], None, metadata)
    task.status = TaskStatus.QUEUED
    manager._compute_queue.append(task.task_id)
    manager._persist()
    task.status = TaskStatus.TERMINATED
    assert not leases.active()
    restored = TaskManager(persist_path=queue)
    restored.restore_queue()
    assert restored.tasks[task.task_id].metadata["held"]
    assert leases.active()[0][1] == task.task_id
    restored.terminate_task(task.task_id)
    assert not leases.active()
