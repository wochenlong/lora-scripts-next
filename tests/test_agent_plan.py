import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import toml
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from mikazuki import agent_access, agent_plan as plan


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_access, "_ROOT", tmp_path / "grants")
    monkeypatch.setattr(plan.leases, "registry_path", lambda: tmp_path / "leases.sqlite3")
    principal = agent_access.Principal("a" * 32, "codex", frozenset(
        {"training.start", "datasets.read", "datasets.write"}), (tmp_path,))
    subset = tmp_path / "dataset" / "2_test"
    subset.mkdir(parents=True)
    (subset / "test.png").write_bytes(b"image")
    (subset / "test.txt").write_text("label")
    tokenizer = tmp_path / "tokenizer"
    tokenizer.mkdir()
    for name in ("tokenizer_config.json", "tokenizer.json"):
        (tokenizer / name).write_text("{}")
    for name in ("dit", "te", "vae"):
        (tmp_path / (name + ".safetensors")).write_bytes(b"weights")
    config = dict(pretrained_model_name_or_path=str(tmp_path / "dit.safetensors"),
                  text_encoder=str(tmp_path / "te.safetensors"), vae=str(tmp_path / "vae.safetensors"),
                  tokenizer_cache_dir=str(tokenizer), train_data_dir=str(subset.parent),
                  output_dir=str(tmp_path / "weights"), logging_dir=str(tmp_path / "log"),
                  output_name="experiment", mixed_precision="bf16", resolution="384,384",
                  max_train_steps=2, seed=42, preview_prompt="A painting", enable_preview=True,
                  preview_steps=6, preview_cfg=1, sample_every_n_steps=1, save_every_n_steps=1)
    status = dict(state="ready", facts={"audit": {"qwen35": True}}, runtime={"python": sys.executable})
    monkeypatch.setattr(plan, "runtime", lambda: None)
    monkeypatch.setattr(plan, "read_status", lambda _: status)
    app = FastAPI()
    app.include_router(plan.router)
    app.include_router(plan.engine_router)
    app.dependency_overrides[plan._authorize] = lambda: principal
    with TestClient(app) as api:
        yield api, config, principal, status


def test_matches_real_launch_without_queue_or_files(setup, tmp_path, monkeypatch):
    api, config, owner, _ = setup
    captured = []
    def create(command, env, metadata):
        captured.append(command)
        return SimpleNamespace(task_id="job", status=None)
    monkeypatch.setattr(plan.process.tm, "create_task", create)
    monkeypatch.setattr(plan.process.tm, "submit", lambda task: None)
    monkeypatch.setattr(plan.process, "_announce_train_log", lambda *args: None)
    before = set(tmp_path.rglob("*"))
    dry = api.post("/agent/training/dry-run", json={"config": config}).json()
    assert dry == api.post("/engines/kohya/dry-run", json={"config": config}).json()
    assert dry["estimated_steps"] == 2 and dry["dataset"]["repeated_images"] == 2
    assert dry["sampling"].endswith("--s 6 --d 42")
    assert before == set(tmp_path.rglob("*")) and not captured
    saved = api.post("/agent/training/plan", json={"config": config}).json()
    assert not captured and saved["config"] == dry["config"]
    checked = plan.revalidate_plan(owner, saved["plan_id"])
    assert plan.execute_plan(owner, checked) == "job"
    assert len(captured) == 1 and captured[0][2:-1] == dry["command"][2:-1]
    assert captured[0][:-1] == checked["command"][:-1]
    actual = toml.load(captured[0][-1])
    assert Path(actual.pop("sample_prompts")).read_text().strip() == dry["sampling"]
    assert actual == dry["config"]


@pytest.mark.parametrize("source", ["dataset/2_test/test.txt", "te.safetensors", "record", "engine"])
def test_changes_invalidate_plan(setup, tmp_path, source):
    api, config, owner, status = setup
    key = api.post("/agent/training/plan", json={"config": config}).json()["plan_id"]
    if source == "record":
        file = plan._storage(owner) / key
        file.write_text(file.read_text().replace("experiment", "other"))
    elif source == "engine":
        status["facts"]["fingerprint"] = "new"
    else:
        (tmp_path / source).write_bytes(b"changed contents")
    with pytest.raises(HTTPException) as exc:
        plan.revalidate_plan(owner, key)
    assert exc.value.detail["code"] == "PLAN_STALE"


def test_invalid_and_engine_errors_are_distinct(setup, tmp_path):
    api, config, owner, status = setup
    def check(**updates):
        return api.post("/agent/training/dry-run", json={"config": dict(config, **updates)})
    assert check(preview_prompt="a --s 10000").status_code == 422
    assert check(command="shell").status_code == 422
    assert check(output_dir=str(tmp_path.parent / "new")).status_code == 403
    assert check(vae=str(tmp_path.parent / "outside.safetensors")).status_code == 403
    status["state"] = "broken"
    assert check().json()["detail"]["code"] == "ENGINE_NOT_READY"


def test_edit_after_validation_prevents_launch_and_releases_lease(setup, tmp_path):
    api, config, principal, _ = setup
    key = api.post("/agent/training/plan", json={"config": config}).json()["plan_id"]
    checked = plan.revalidate_plan(principal, key)
    (tmp_path / "dataset/2_test/test.txt").write_text("edited")
    with pytest.raises(HTTPException) as exc:
        plan.execute_plan(principal, checked)
    assert exc.value.detail == {"code": "PLAN_STALE"}
    assert not plan.leases.active() and not Path(config["output_dir"]).exists()
