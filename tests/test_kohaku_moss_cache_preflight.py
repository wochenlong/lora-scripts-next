import json
import sqlite3
from contextlib import closing

import pytest

from mikazuki.engines.kohaku_moss.preflight import run_preflight
from mikazuki.engines.kohaku_moss.settings import Runtime


@pytest.fixture
def config(tmp_path):
    for name in ("transformer", "text_encoder", "vae"):
        folder = tmp_path / "model" / name
        folder.mkdir(parents=True)
        (folder / "config.json").write_text("{}")
    data = tmp_path / "images"
    data.mkdir()
    (data / "sample.jpg").touch()
    return dict(pretrained_model_name_or_path="model", train_data_dir="images",
                output_name="test", output_dir="output", resolution_mode="square_crop",
                target_area=262144, latent_cache="offline", text_cache="offline")


def store(directory, kind, suffix=".db", *, empty=False):
    directory.mkdir(exist_ok=True)
    build = (dict(resolution_mode="square_crop", target_area=262144) if kind == "latents"
             else dict(caption={"template": "nl", "keep": []}, seed=0))
    (directory / f"{kind}.settings.json").write_text(json.dumps([{}, dict(build, cache_dtype="bf16")]))
    path = directory / (kind + suffix)
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE kv (key BLOB PRIMARY KEY, value BLOB)")
        db.execute("INSERT INTO kv VALUES (?,?)", (b"m:key" if empty else b"t:key", b"data"))
        db.commit()
    return path


def test_missing_offline_cache_reports_both_without_creating_files(config, tmp_path):
    result = run_preflight(config, Runtime(tmp_path))
    assert not result["ok"]
    assert len(result["errors"]) == 2
    for key, error in zip(("latent_cache", "text_cache"), result["errors"]):
        assert key in error and "online" in error
    assert not (tmp_path / "images/cache").exists()
    for mode in ("online", "off"):
        assert run_preflight(dict(config, latent_cache=mode, text_cache=mode), Runtime(tmp_path))["ok"]


def test_main_and_rank_shard_are_accepted_and_checked_independently(config, tmp_path):
    folder = tmp_path / "images/cache"
    store(folder, "latents")
    store(folder, "text", ".r0.kv")
    assert run_preflight(config, Runtime(tmp_path))["ok"]
    errors = run_preflight(dict(config, target_area=65536), Runtime(tmp_path))["errors"]
    assert len(errors) == 1 and "target_area" in errors[0]
    errors = run_preflight(dict(config, caption_mode="tags"), Runtime(tmp_path))["errors"]
    assert len(errors) == 1 and "caption" in errors[0]


@pytest.mark.parametrize("damage", ["metadata", "store", "empty", "missing"])
def test_custom_text_cache_rejected_before_start(config, tmp_path, damage):
    directory = tmp_path / "custom cache"
    path = store(directory, "text", empty=damage == "empty")
    if damage == "metadata":
        (directory / "text.settings.json").write_text("{")
    if damage == "store":
        path.write_bytes(b"invalid")
    if damage == "missing":
        path.unlink()
    config.update(cache_dir=directory.name, latent_cache="online")
    result = run_preflight(config, Runtime(tmp_path), materialize=True)
    assert not result["ok"]
    assert len(result["errors"]) == 1 and "text_cache" in result["errors"][0]
    assert "custom cache" in result["errors"][0]


@pytest.mark.parametrize("free, blocked", [(1, True), (129, False)])
def test_online_cache_space(config, tmp_path, monkeypatch, free, blocked):
    from mikazuki.engines import disk_space

    seen = []
    monkeypatch.setattr(disk_space, "available", lambda path: seen.append(path) or free * disk_space.MIB)
    settings = dict(config, latent_cache="online", text_cache="online", cache_dir="other/cache")
    result = run_preflight(settings, Runtime(tmp_path))
    assert seen == [tmp_path / "other/cache"]
    assert result["ok"] != blocked
    assert "缓存盘空间不足" in str(result["errors" if blocked else "warnings"])
    assert not seen[0].exists()
