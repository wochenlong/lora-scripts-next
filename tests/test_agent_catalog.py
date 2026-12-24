import json
import re
from pathlib import Path

import pytest
from fastapi import HTTPException

from mikazuki.agent_access import Principal
from mikazuki.agent_catalog import catalog, validate_config


@pytest.fixture
def client(tmp_path):
    for directory, name in [
        ("transformer", "diffusion_pytorch_model-00001-of-00002.safetensors"),
        ("transformer", "diffusion_pytorch_model-00002-of-00002.safetensors"),
        ("text_encoder", "model.safetensors"), ("vae", "diffusion_pytorch_model.safetensors"),
        ("tokenizer", "tokenizer.json"), ("tokenizer", "tokenizer_config.json"),
    ]:
        folder = tmp_path / directory
        folder.mkdir(exist_ok=True)
        (folder / name).write_bytes(b"test")
    return Principal("id", "agent", frozenset(["datasets.read"]), (tmp_path,))


def test_defaults_match_native_moss_definition(client):
    result = catalog(0, principal=client)
    assert result.missing == []
    assert len(result.components["pretrained_model_name_or_path"]["files"]) == 2
    source = Path("mikazuki/schema/moss-image-lora.ts").read_text(encoding="utf8")
    shared = re.findall(r"^\s*(\w+): Schema\.\w+\(.*?\.default\(([^)]+)\)", source, re.M)
    checked = set()
    for key, value in shared:
        if key in result.candidate:
            assert result.candidate[key] == json.loads(value), key
            checked.add(key)
    assert len(checked) >= 20
    for name in ("text_encoder", "pretrained_model_name_or_path", "vae", "tokenizer_cache_dir"):
        assert name in result.parameters["required"] and name + ": Schema.string()" in source


def test_no_parent_fallback_or_partial_shards(client, tmp_path):
    with pytest.raises(HTTPException):
        catalog(0, "absent", principal=client)
    with pytest.raises(HTTPException):
        catalog(0, "..", principal=client)
    (tmp_path / "tokenizer/tokenizer_config.json").unlink()
    second = "diffusion_pytorch_model-00002-of-00002.safetensors"
    (tmp_path / "transformer" / second).unlink()
    result = catalog(0, principal=client)
    assert result.missing == ["pretrained_model_name_or_path", "tokenizer_cache_dir"]
    assert not set(result.candidate).intersection(result.missing)
    assert result.components[result.missing[0]]["missing"] == [second]


def test_candidate_without_saved_config(client):
    config = catalog(0, principal=client).candidate
    config.update(output_dir="out", logging_dir="log", output_name="sample", train_data_dir="in",
                  max_train_steps=2, save_every_n_steps=1, sample_every_n_steps=1, preview_prompt="portrait")
    assert validate_config(config) == config
    for update in ({"resolution": "379,384"}, {"cache_latents": False}, {"max_train_steps": "2"},
                   {"network_module": "other"}, {"preview_prompt": "text --w 8192"},
                   {"sample_every_n_steps": 3}, {"custom_args": "--exec"}):
        with pytest.raises(ValueError):
            validate_config({**config, **update})
