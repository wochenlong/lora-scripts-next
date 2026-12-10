from pathlib import Path

import pytest
import toml

from mikazuki.utils.lr_schedule import normalize_cosine_floor
from mikazuki.utils.config_export import normalize_config_for_export
from mikazuki.engines.musubi.adapter import adapt_config as musubi_adapt
from mikazuki.engines.musubi.settings import RuntimeConfig
from mikazuki.engines.kohaku_moss.adapter import adapt_config as kohaku_adapt
from mikazuki.engines.kohaku_moss.settings import Runtime


@pytest.mark.parametrize("ratio", [0, 0.1, 1, "0.2"])
def test_native_floor_normalizes_and_exports(ratio):
    config = {"model_train_type": "sdxl-lora", "lr_scheduler": "cosine_with_min_lr", "lr_scheduler_min_lr_ratio": ratio}
    normalize_cosine_floor(config)
    assert config["lr_scheduler_min_lr_ratio"] == float(ratio)
    assert config["lr_scheduler_num_cycles"] == 1
    exported, _ = normalize_config_for_export(config, page_train_type="sdxl-lora")
    assert toml.loads(toml.dumps(exported))["lr_scheduler_min_lr_ratio"] == float(ratio)


@pytest.mark.parametrize("value", [-0.1, 1.1, float("nan"), float("inf"), True, "bad"])
def test_reject_invalid_ratios(value):
    with pytest.raises(ValueError, match="lr_scheduler_min_lr_ratio"):
        normalize_cosine_floor({"lr_scheduler": "cosine_with_min_lr", "lr_scheduler_min_lr_ratio": value})
    with pytest.raises(ValueError, match="lr_min_value"):
        kohaku_adapt({"pretrained_model_name_or_path": "models", "train_data_dir": "data", "output_dir": "out", "output_name": "floor-test", "lr_min_value": value, "lr_warmup_steps": 0}, Runtime(Path.cwd()))


@pytest.mark.parametrize("cycles", [0, -1, True, float("nan"), float("inf"), "bad"])
def test_reject_invalid_cycles(cycles):
    with pytest.raises(ValueError, match="lr_scheduler_num_cycles"):
        normalize_cosine_floor({"lr_scheduler": "cosine_with_min_lr", "lr_scheduler_num_cycles": cycles})


def test_old_scheduler_is_unchanged():
    config = {"lr_scheduler": "cosine_with_restarts", "lr_scheduler_num_cycles": 3}
    before = dict(config)
    normalize_cosine_floor(config)
    assert config == before


@pytest.mark.parametrize("overrides", [{"optimizer_type": "RAdamScheduleFree"}, {"lr_scheduler_type": "StepLR"}])
def test_reject_silently_ignored_floor(overrides):
    with pytest.raises(ValueError):
        normalize_cosine_floor({"lr_scheduler": "cosine_with_min_lr", **overrides})


@pytest.mark.parametrize("family", ["krea2", "ideogram4"])
def test_musubi_adapter_passes_native_parameters(tmp_path, family):
    train = tmp_path / "train"
    train.mkdir()
    rt = RuntimeConfig(musubi_root=tmp_path, python=Path(__import__('sys').executable), lora_next_root=tmp_path,
                       output_dir=tmp_path / "out", logging_dir=tmp_path / "log", cache_dir=tmp_path / "cache")
    config = {"dit": "dit.safetensors", "vae": "vae.safetensors", "text_encoder": "te.safetensors",
              "train_data_dir": str(train), "lr_scheduler": "cosine_with_min_lr", "lr_scheduler_min_lr_ratio": 0,
              "lr_scheduler_num_cycles": 1, "learning_rate": "1e-4", "max_train_steps": 20}
    adapted = musubi_adapt(config, rt, "test", family=family)
    assert adapted.values["lr_scheduler_min_lr_ratio"] == 0
    assert adapted.values["lr_scheduler_num_cycles"] == 1
    assert config["learning_rate"] == "1e-4"


def test_kohaku_native_mapping(tmp_path):
    config = {"pretrained_model_name_or_path": "models", "train_data_dir": "data", "output_dir": "out", "output_name": "floor-test",
              "lr_scheduler_mode": "cosine", "lr_min_value": 0.2, "lr_warmup_steps": 2, "max_train_steps": 20}
    adapted = kohaku_adapt(config, Runtime(tmp_path))
    assert adapted.values["SCHEDULE"] == {"mode": "cosine", "min_value": 0.2, "warmup": 2, "end": -1}
