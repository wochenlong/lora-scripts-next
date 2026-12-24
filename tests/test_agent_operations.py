"""Offline workflow fixtures. No model rendering, installer or pickle loading."""
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import toml
from fastapi import HTTPException
from PIL import Image

from mikazuki import agent_access as auth, agent_jobs as jobs, agent_operations as ops
from mikazuki import agent_plan as plans, agent_resume as resume, agent_setup as setup, agent_submissions as sub
from mikazuki.tasks import LANE_COMPUTE, TaskStatus, TaskManager


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    monkeypatch.setattr(auth, "_ROOT", tmp_path / "grants")
    monkeypatch.setattr(plans.leases, "registry_path", lambda: tmp_path / "locks.sqlite")
    owner = auth.Principal("a"*32, "local", auth.SCOPES, (tmp_path,))
    subset = tmp_path / "dataset" / "1_me"
    subset.mkdir(parents=True)
    (subset / "x.png").write_bytes(b"data")
    (subset / "x.txt").write_text("x")
    tok = tmp_path / "tokenizer"
    tok.mkdir()
    for name in ("tokenizer_config.json", "tokenizer.json"):
        (tok / name).write_text("{}")
    for name in ("dit", "te", "vae"):
        (tmp_path / (name + ".safetensors")).write_bytes(b"fixture")
    cfg = dict(pretrained_model_name_or_path=str(tmp_path / "dit.safetensors"),
               text_encoder=str(tmp_path / "te.safetensors"), vae=str(tmp_path / "vae.safetensors"),
               tokenizer_cache_dir=str(tok), train_data_dir=str(subset.parent),
               output_dir=str(tmp_path / "out"), logging_dir=str(tmp_path / "log"),
               output_name="mei", resolution="384,384", save_state=True, sample_at_first=True,
               max_train_steps=20, seed=42, preview_prompt="portrait", sample_every_n_steps=5,
               save_every_n_steps=5)
    monkeypatch.setattr(plans, "read_status", lambda _: dict(state="ready", facts={"audit": {"qwen35": True}},
                                                           runtime={"python": sys.executable}))
    key = plans.plan_training(plans.PlanRequest(config=cfg), owner).plan_id
    task = SimpleNamespace(task_id="job", status=TaskStatus.FINISHED, lane=LANE_COMPUTE,
                           metadata=dict(actor="agent", client_id=owner.client_id, plan_id=key,
                                         agent_plan_id=key, client="local"))
    monkeypatch.setattr(jobs, "tm", SimpleNamespace(tasks={"job": task}))
    with sub._db() as db:
        db.execute("INSERT INTO submissions VALUES (?,?,?,?,?)", (owner.client_id, "call", "test", key, "job"))
    return owner, key, cfg, task


def test_resume_position():
    import runpy
    position = runpy.run_path(str(Path(plans.__file__).parents[1] / "vendor/sd-scripts/library/resume_position.py"))["resume_position"]
    assert position(12, 10, 1) == (1, 2)
    assert position(12, 11, 2) == (2, 0)
    assert position(13, 11, 2) == (2, 2)


def test_cache_retry(fixture):
    owner, _, cfg, _ = fixture
    cache = Path(cfg["train_data_dir"]) / "1_me/x_moss_te.npz"
    cache.write_bytes(b"old")
    plan = plans.dry_run_training(plans.PlanRequest(config=cfg), owner)
    assert not plan.config["cache_latents_to_disk"] and not plan.config["cache_text_encoder_outputs_to_disk"]
    assert cache.read_bytes() == b"old"


def test_history_diagnostics_and_backup(fixture):
    owner, key, cfg, task = fixture
    assert ops.history(10, 0, owner)["items"][0]["state"] == "succeeded"
    task.metadata["last_log_lines"] = ["CUDA out of memory: private-token"]
    data = ops.diagnose("job", owner)
    assert data["findings"][0]["code"] == "OUT_OF_MEMORY"
    assert "private-token" not in json.dumps(data)
    changed = ops.revise(ops.Revision(plan_id=key, changes={"network_dim": 4}), owner)
    assert changed["backup_id"] == key and changed["plan"]["plan_id"] != key
    assert ops.get_config(key, owner)["config"] == cfg
    assert ops.revise(ops.Revision(plan_id=key, changes={}), owner)["plan"]["config"]["network_dim"] == 16
    other = auth.Principal("b"*32, "local", auth.SCOPES, owner.roots)
    assert not ops.history(10, 0, other)["items"]
    for action in (lambda: ops.diagnose("job", other), lambda: ops.get_config(key, other),
                   lambda: ops.artifacts("job", other)):
        with pytest.raises(HTTPException) as err:
            action()
        assert err.value.status_code == 404


def test_preview_and_rank(fixture):
    owner, key, cfg, _ = fixture
    root = Path(cfg["output_dir"])
    sample = root / "sample"
    sample.mkdir(parents=True)
    Path(cfg["logging_dir"]).mkdir()
    (plans._storage(owner) / (key + ".toml")).write_text(toml.dumps(cfg))
    for name in ["mei", "mei-step00000005", "mei-step00000020", "other"]:
        (root / (name + ".safetensors")).write_bytes(b"test")
    for i in (0, 5, 20):
        Image.new("RGB", (10, 10)).save(sample / f"mei_{i:06d}_00_20261010101010_42.png")
    info = ops.artifacts("job", owner)
    assert len(info["weights"]) == 3 and info["baseline_available"]
    assert sum(item["final"] for item in info["weights"]) == 1
    previews = {item["step"]: item["id"] for item in info["previews"]}
    assert ops.preview("job", previews[5], owner)["mime"] == "image/png"
    with pytest.raises(HTTPException):
        ops.preview("job", "../../outside", owner)
    scores = {previews[k]: {"quality": v, "overfitRisk": .1} for k, v in [(0, .1), (5, .7), (20, .9)]}
    review = ops.Review(job_id="job", scores=scores)
    assert ops.compare(review, owner)["topK"][0]["artifactId"] == "mei-step00000020.safetensors"
    review.scores.pop(previews[0])
    assert not ops.compare(review, owner)["topK"]


def test_trusted_snapshot_resume(fixture, tmp_path, monkeypatch):
    owner, key, cfg, task = fixture
    task.status = TaskStatus.FAILED
    folder = Path(cfg["output_dir"]) / "mei-step00000005-state"
    folder.mkdir(parents=True)
    request = resume.Resume(job_id="job", step=5, output_dir=str(tmp_path / "out2"), logging_dir=str(tmp_path / "log2"))
    with pytest.raises(HTTPException):
        resume.plan_resume(request, owner)
    (folder / "model.safetensors").write_bytes(b"weight")
    with pytest.raises(HTTPException):
        resume.approve(owner.client_id, key, 5)
    for file in resume._FILES:
        (folder / file).write_bytes(b"fixture")
    (folder / "train_state.json").write_text('{"current_step":5}')
    (Path(cfg["train_data_dir"]) / "1_me/x_moss_te.npz").write_bytes(b"cache")
    resume.approve(owner.client_id, key, 5)
    result = resume.plan_resume(request, owner)
    assert result["remaining_steps"] == 15
    saved = plans.revalidate_plan(owner, result["plan"]["plan_id"])
    captured = {}
    def launch(path, *args, **kwargs):
        captured.update(toml.load(path))
        return SimpleNamespace(data={"task_id": "next"})
    monkeypatch.setattr(plans.process, "run_train", launch)
    assert plans.execute_plan(owner, saved) == "next"
    assert captured["skip_until_initial_step"] and Path(captured["resume"]).parent.name == "approved"
    (Path(captured["resume"]) / "scheduler.bin").write_bytes(b"tampered")
    with pytest.raises(HTTPException):
        resume.bind_checkpoint(owner, saved, saved["checkpoint"])


def test_install_requires_confirmation(fixture, tmp_path, monkeypatch):
    from mikazuki.engines.kohya import routes
    from mikazuki.engines.kohya.settings import Runtime
    owner, *_ = fixture
    calls = []
    monkeypatch.setattr(routes, "runtime", lambda: Runtime(tmp_path))
    monkeypatch.setattr(routes, "read_status", lambda _: {"state": "missing"})
    monkeypatch.setattr(routes, "resolve_download_sources", lambda _: None)
    def start(*args):
        calls.append(args)
        return {"task_id": "install"}
    monkeypatch.setattr(routes, "start_install", start)
    plan = setup.kohya(setup.Confirmation(), owner)
    assert not calls
    with pytest.raises(HTTPException):
        setup.kohya(setup.Confirmation(confirm="stale"), owner)
    assert setup.kohya(setup.Confirmation(confirm=plan["confirm"]), owner)["job_id"] == "install"
    assert len(calls) == 1


def test_download_integrity_and_authorization(fixture, tmp_path, monkeypatch):
    import requests
    from contextlib import nullcontext
    from threading import Event
    owner, *_ = fixture
    manager = TaskManager(persist_path=tmp_path / "queue.json")
    monkeypatch.setattr(setup, "tm", manager)
    item = {"name": "transformer/a.safetensors", "size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}
    monkeypatch.setattr(setup, "_manifest", lambda: {"revision": "fake", "files": [item]})
    response = SimpleNamespace(raise_for_status=lambda: None, iter_content=lambda _: [b"xyz"])
    monkeypatch.setattr(requests.Session, "get", lambda *a, **kw: nullcontext(response))
    with pytest.raises(ValueError):
        setup._fetch(tmp_path, "fake", item)
    assert not (tmp_path / item["name"]).exists()
    response.iter_content = lambda _: [b"abc"]
    event = Event()
    release = setup.leases.release
    def finish(token):
        release(token)
        event.set()
    monkeypatch.setattr(setup.leases, "release", finish)
    preview = setup.moss(setup.Assets(root=0), owner)
    assert preview["bytes"] == 3 and not manager.tasks
    job = setup.moss(setup.Assets(root=0, confirm=preview["confirm"]), owner)
    assert event.wait(5)
    assert jobs._visible(manager.tasks[job["job_id"]], owner)
    assert (tmp_path / item["name"]).read_bytes() == b"abc"
    assert setup.moss(setup.Assets(root=0), owner)["missing"] == []
