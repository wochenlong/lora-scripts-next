from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from PIL import Image

from mikazuki import agent_access as access, agent_preparation as prep
from mikazuki.datasets import leases
from mikazuki.tagger import caption_api
from mikazuki.tagger.caption_job import CaptionJobManager
from mikazuki.tagger.caption_store import CaptionJobStore
from mikazuki.tagger.task_bridge import CaptionTaskBridge
from mikazuki.tasks import TaskManager


@pytest.fixture
def env(tmp_path, monkeypatch):
    source, target = tmp_path / "src", tmp_path / "target"
    source.mkdir()
    target.mkdir()
    for name in ("a", "b", "c"):
        Image.new("RGB", (8, 8), "green").save(source / (name + ".png"))
    (source / "a.txt").write_text("original")
    monkeypatch.setattr(access, "_ROOT", tmp_path / "grants")
    monkeypatch.setattr(leases, "registry_path", lambda: tmp_path / "leases.db")
    principal = access.Principal("abc", "test", {"datasets.read", "datasets.write"}, (source, target))
    tm = TaskManager(persist_path=tmp_path / "queue.json")
    manager = CaptionJobManager(object(), job_store=CaptionJobStore(tmp_path / "captions.db"),
                                task_bridge=CaptionTaskBridge(tmp_path / "archive", tm))
    monkeypatch.setattr(prep, "manager", manager)
    monkeypatch.setattr(prep, "_ready", lambda options: None)
    monkeypatch.setattr(manager, "_prepare_tag_model", lambda req: None)
    monkeypatch.setattr(manager, "_generate_tags", lambda path, req: ["green"])
    return principal, source, manager, tm


def test_inspect(env):
    principal, source, _, _ = env
    sub = source / "12_name"
    sub.mkdir()
    (sub / "a.jpg").write_bytes(b"broken")
    Image.new("RGB", (4, 4)).save(sub / "a.png")
    report = prep.inspect_dataset(prep.Source(source_root=0), principal)
    assert [s["repeats"] for s in report["subsets"]] == [1, 12]
    assert report["subsets"][0]["paired"] == 1
    assert {i["code"] for i in report["issues"]} == {"bad_image", "duplicate_stem", "missing_caption"}
    with pytest.raises(HTTPException):
        prep.prepare(prep.Preparation(source_root=0, target_root=1), principal)


@pytest.mark.parametrize("items", [[], [{"index": 0, "status": "interrupted"}]])
def test_retry_interrupted_trial(env, monkeypatch, items):
    principal, _, manager, _ = env
    key = prep.prepare(prep.Preparation(source_root=0, target_root=1, subset="1_name"), principal)["id"]
    state, _ = prep._load(principal, key, True)
    state["options"] = prep.TagOptions().dict()
    state["jobs"] = [dict(job_id="old", images=list(state["images"])[:1], action="trial")]
    prep._save(principal, state)
    monkeypatch.setattr(manager, "detail", lambda _: {"phase": "error", "report": {"items": items}})
    assert prep.retry(key, principal)["total"] == 1
    manager._thread.join(5)


def test_trial_batch_retry_and_rollback(env, monkeypatch):
    principal, source, manager, tm = env
    before = {p.name: p.read_bytes() for p in source.iterdir()}
    created = prep.prepare(prep.Preparation(source_root=0, target_root=1, subset="1_name"), principal)
    key = created["id"]
    root = Path(created["path"]) / "1_name"
    with pytest.raises(HTTPException):
        prep.batch(key, principal)
    one = prep.trial(key, prep.TagOptions(), principal)
    manager._thread.join(5)
    assert tm.tasks[one["job_id"]].metadata["client_id"] == principal.client_id
    assert one["mode"] == "tag" and one["total"] == 1
    assert prep.get_preparation(key, principal)["pairs"][0]["tags"] == ["green"]
    assert (root / "a.txt").read_text().strip() == "green"
    calls = []

    def generate(path, req):
        calls.append(path.name)
        if path.name == "b.png" and calls.count("b.png") == 1:
            raise RuntimeError("local failure")
        return ["green"]

    monkeypatch.setattr(manager, "_generate_tags", generate)
    assert prep.batch(key, principal)["total"] == 2
    manager._thread.join(5)
    assert prep.retry(key, principal)["total"] == 1
    manager._thread.join(5)
    assert calls == ["b.png", "c.png", "b.png"]
    result = prep.get_preparation(key, principal)
    assert result["originals_unchanged"] and result["issues"] == []
    assert result["subsets"][0]["paired"] == 3
    with pytest.raises(HTTPException):
        prep.retry(key, principal)
    lease = leases.acquire([root], "training")
    with pytest.raises(HTTPException):
        prep.rollback(key, principal)
    leases.release(lease)
    assert sum(r["restored"] for r in prep.rollback(key, principal)["results"]) == 3
    assert before == {p.name: p.read_bytes() for p in source.iterdir()}
    assert before == {p.name: p.read_bytes() for p in root.iterdir()}


def test_source_or_copy_changes_stop_tagging(env):
    principal, source, _, _ = env
    req = prep.Preparation(source_root=0, target_root=1, files=["a.png"])
    created = prep.prepare(req, principal)
    (source / "a.txt").write_text("EDIT")
    assert not prep.get_preparation(created["id"], principal)["originals_unchanged"]
    with pytest.raises(HTTPException):
        prep.trial(created["id"], prep.TagOptions(), principal)
    (source / "a.txt").write_text("original")
    (Path(created["path"]) / "a.txt").write_text("manual edit")
    with pytest.raises(HTTPException):
        prep.trial(created["id"], prep.TagOptions(), principal)
    (Path(created["path"]) / "a.png").write_bytes(b"changed")
    with pytest.raises(HTTPException):
        prep.trial(created["id"], prep.TagOptions(), principal)


def test_parameter_correction_and_upload_schema():
    from mikazuki.datasets.api import router
    app = FastAPI()
    app.include_router(router)
    content = app.openapi()["paths"]["/datasets/{name}/upload"]["post"]["requestBody"]["content"]
    schema = content["multipart/form-data"]["schema"]
    assert schema["required"] == ["files"]
    assert schema["properties"]["conflict"]["enum"] == ["skip", "overwrite"]
    with pytest.raises(HTTPException) as err:
        caption_api._snapshot_request(caption_api.CaptionJobRequest(
            path=".", mode="tag", model_id="wd14-convnextv2-v2", runtime="local",
            concurrency=1, use_cache=False))
    assert err.value.detail["unsupported"] == ["concurrency", "use_cache"]
    assert err.value.detail["allowed"]["layout"]["enum"] == ["tags_only"]


def test_cache_miss_never_contacts_hub(monkeypatch):
    from mikazuki.tagger.interrogators import wd14
    calls = []

    def missing(**kwargs):
        calls.append(kwargs.get("local_files_only"))
        raise FileNotFoundError()

    monkeypatch.setattr(wd14, "hf_hub_download", missing)
    monkeypatch.setattr(wd14, "local_model_asset_paths", lambda *a: None)
    model = wd14.WaifuDiffusionInterrogator("test", repo_id="offline")
    with pytest.raises(RuntimeError):
        model.load(local_files_only=True)
    assert calls == [True]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_http_isolation(env):
    principal, _, _, _ = env
    app = FastAPI()
    app.include_router(prep.router, prefix="/api")
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1111))

    def auth(*scopes):
        return {"Authorization": "Bearer " + access.pair("test", scopes, principal.roots)["token"]}

    me = auth(*principal.scopes)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost/api/agent/") as api:
        body = {"source_root": 0, "target_root": 1, "files": ["a.png"], "subset": "1_name"}
        assert (await api.post("preparations", json=body, headers=auth("datasets.write"))).status_code == 403
        assert (await api.post("preparations", json={**body, "files": ["../foo.jpg"]}, headers=me)).status_code == 422
        result = (await api.post("preparations", json=body, headers=me)).json()
        path = "preparations/" + result["id"]
        assert (await api.get(path, headers=auth(*principal.scopes))).status_code == 404
        assert (await api.get(path, headers=me)).status_code == 200
        assert (await api.post(path + "/trial", json={"runtime": "api"}, headers=me)).status_code == 422
