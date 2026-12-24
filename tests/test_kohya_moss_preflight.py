"""Exercise the mounted Kohya handler without CUDA, installs or model downloads."""
import asyncio

import pytest

from mikazuki.engines.runner import RunContext


@pytest.fixture
def target(tmp_path, monkeypatch):
    import mikazuki.app.application  # noqa: F401
    from mikazuki.engines.kohya import extension_state, preflight, routes, run

    audit = {"ok": True, "transformers": "5.17.0"}
    status = {"state": "ready", "runtime": {"python": "test-python"},
              "facts": {"mode": "standalone", "audit": audit}}
    monkeypatch.setattr(preflight, "read_status", lambda rt: status)
    monkeypatch.setattr(extension_state, "read_status", lambda rt: status)
    monkeypatch.setattr(preflight, "audit_python", lambda p: audit)
    monkeypatch.setattr(routes, "start_install", lambda *a, **k: pytest.fail("unexpected install"))
    monkeypatch.setattr(run.process, "run_train", lambda *a, **k: pytest.fail("unexpected launch"))
    config = {
        "model_train_type": "moss-image-lora",
        "pretrained_model_name_or_path": str(tmp_path / "dit.safetensors"),
        "text_encoder": str(tmp_path / "te-00001-of-00002.safetensors"),
        "vae": str(tmp_path / "vae.safetensors"),
        "tokenizer_cache_dir": str(tmp_path),
    }
    for name in ("dit.safetensors", "te-00001-of-00002.safetensors",
                 "te-00002-of-00002.safetensors", "vae.safetensors",
                 "tokenizer.json", "tokenizer_config.json"):
        (tmp_path / name).write_bytes(b"{}")
    return config, status, routes, run


def test_preflight_moss_and_legacy_environment_only(target):
    config, _, routes, _ = target
    for payload in ({}, {"model_train_type": "sd-lora"}, config):
        assert asyncio.run(routes.preflight(payload)).data["ok"]


def test_reject_non_object_and_non_first_shard(target):
    config, _, routes, _ = target
    assert asyncio.run(routes.preflight([])).status == "fail"
    config["text_encoder"] = config["text_encoder"].replace("te-00001", "te-00002")
    result = asyncio.run(routes.preflight(config))
    assert result.data["code"] == "MOSS_SHARD_INVALID"
    assert result.data["field"] == "text_encoder"


def test_live_audit_replaces_stale_ready_flag(target, monkeypatch):
    from mikazuki.engines.kohya import preflight

    config, status, routes, _ = target
    status["facts"]["mode"] = "main_env"
    monkeypatch.setattr(preflight, "audit_main_env_python", lambda p: {"ok": True, "transformers": "4.51.3"})
    assert asyncio.run(routes.preflight({})).data["ok"]
    result = asyncio.run(routes.preflight(config))
    assert result.status == "fail"
    assert result.data["code"] == "MOSS_STACK_INCOMPATIBLE"
    assert result.data["field"] == "transformers"
    assert result.data["suggestion"]


@pytest.mark.parametrize("missing,field", [
    ("dit.safetensors", "pretrained_model_name_or_path"),
    ("te-00002-of-00002.safetensors", "text_encoder"),
    ("tokenizer.json", "tokenizer_cache_dir"),
    ("tokenizer_config.json", "tokenizer_cache_dir"),
    ("vae.safetensors", "vae"),
])
def test_missing_component_preflight_matches_submit(tmp_path, target, missing, field):
    config, _, routes, run = target
    (tmp_path / missing).unlink()
    result = asyncio.run(routes.preflight(config))
    ctx = RunContext(timestamp="test", autosave_dir=str(tmp_path),
                     model_train_type="moss-image-lora", gpu_ids=[])
    submitted = run.handle_run(config.copy(), ctx)
    assert result.status == submitted.status == "fail"
    assert result.data == submitted.data
    assert result.data["field"] == field
    assert missing in result.message
    assert result.data["suggestion"]
    assert not (tmp_path / "test.toml").exists()
