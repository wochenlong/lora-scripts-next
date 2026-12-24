"""Closed, executable subset of the native MOSS SFT recipe for local clients."""
import re
import stat
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StrictBool, confloat, conint, constr, root_validator

from mikazuki.agent_access import Principal, require_scope

router = APIRouter(prefix="/agent", tags=["agent"])
Text = constr(strict=True, strip_whitespace=True, min_length=1, max_length=1024, regex=r"^[^\x00-\x1f]+$")
Interval = conint(strict=True, ge=1, le=100000)
Bucket = conint(strict=True, ge=256, le=2048, multiple_of=16)


class MossConfig(BaseModel):
    pretrained_model_name_or_path: Text
    text_encoder: Text
    vae: Text
    tokenizer_cache_dir: Text
    train_data_dir: Text
    output_dir: Text
    logging_dir: Text
    output_name: constr(strict=True, regex=r"^[A-Za-z0-9_-]{1,96}$")
    log_with: Literal["tensorboard"] = "tensorboard"
    resolution: constr(strict=True, regex=r"^[1-9][0-9]{2,3},[1-9][0-9]{2,3}$") = "1024,1024"
    enable_bucket: StrictBool = True
    min_bucket_reso: Bucket = 256
    max_bucket_reso: Bucket = 2048
    bucket_reso_steps: Literal[16] = 16
    train_batch_size: conint(strict=True, ge=1, le=16) = 1
    max_train_steps: Interval
    save_every_n_steps: Interval
    save_state: StrictBool = False
    sample_at_first: StrictBool = False
    save_model_as: Literal["safetensors"] = "safetensors"
    mixed_precision: Literal["bf16"] = "bf16"
    save_precision: Literal["bf16"] = "bf16"
    gradient_checkpointing: StrictBool = True
    network_train_unet_only: Literal[True] = True
    network_module: Literal["networks.lora_generic"] = "networks.lora_generic"
    network_dim: conint(strict=True, ge=1, le=256) = 16
    network_alpha: conint(strict=True, ge=1, le=256) = 16
    learning_rate: confloat(strict=True, gt=0, le=0.01, allow_inf_nan=False) = 0.0001
    optimizer_type: Literal["AdamW"] = "AdamW"
    lr_scheduler: Literal["constant"] = "constant"
    caption_extension: Literal[".txt"] = ".txt"
    cache_latents: StrictBool = True
    cache_latents_to_disk: StrictBool = True
    cache_text_encoder_outputs: StrictBool = True
    cache_text_encoder_outputs_to_disk: StrictBool = True
    vae_batch_size: conint(strict=True, ge=1, le=16) = 1
    moss_max_token_length: conint(strict=True, ge=1, le=4096) = 4096
    convrot_int8_text_encoder: StrictBool = False
    sdpa: StrictBool = True
    max_data_loader_n_workers: Literal[0] = 0
    seed: conint(strict=True, ge=0, le=2147483647) = 42
    enable_preview: Literal[True] = True
    sample_every_n_steps: Interval
    preview_prompt: Text
    preview_steps: conint(strict=True, ge=1, le=100) = 6
    preview_cfg: confloat(ge=0, le=30, allow_inf_nan=False) = 1.0

    class Config:
        extra = "forbid"

    @root_validator(skip_on_failure=True)
    def dependencies(cls, values):
        lo, hi = values["min_bucket_reso"], values["max_bucket_reso"]
        if not all(lo <= n <= hi and n % 16 == 0 for n in map(int, values["resolution"].split(","))):
            raise ValueError("resolution outside bucket range or not aligned to 16")
        for name in ("cache_latents", "cache_text_encoder_outputs"):
            if values[name + "_to_disk"] and not values[name]:
                raise ValueError(name + " required for disk cache")
        for name in ("sample_every_n_steps", "save_every_n_steps"):
            if values[name] > values["max_train_steps"]:
                raise ValueError(name + " exceeds max_train_steps")
        if "--" in values["preview_prompt"]:
            raise ValueError("preview_prompt must be plain text")
        return values


def validate_config(config: dict) -> dict:
    return MossConfig(**config).dict()


class Catalog(BaseModel):
    version: Literal[1] = 1
    model: Literal["moss-image-sft"] = "moss-image-sft"
    engine: Literal["kohya"] = "kohya"
    target: Literal["lora"] = "lora"
    parameters: dict
    constraints: dict
    candidate: dict
    components: dict
    missing: list[str]


def _regular(file: Path):
    try:
        info = file.lstat()
        return (stat.S_ISREG(info.st_mode) and info.st_size > 0
                and not getattr(info, "st_file_attributes", 0) & 0x400)
    except OSError:
        return False


def _weights(folder, stem):
    single = folder / (stem + ".safetensors")
    if _regular(single):
        return [single]
    first = sorted(folder.glob(stem + "-00001-of-?????.safetensors"))
    if len(first) != 1:
        return []
    count = first[0].stem[-5:]
    if not re.fullmatch("[0-9]{5}", count) or not 1 <= int(count) <= 256:
        return []
    return [folder / f"{stem}-{i:05d}-of-{count}.safetensors" for i in range(1, int(count) + 1)]


@router.get("/catalog", openapi_extra={"agent_tool": "get_training_catalog", "agent_scope": "datasets.read",
                                       "agent_output": Catalog.schema()})
def catalog(root: int, relative: str = ".", model: Literal["moss-image-sft"] = "moss-image-sft",
            engine: Literal["kohya"] = "kohya", target: Literal["lora"] = "lora",
            principal: Principal = Depends(require_scope("datasets.read"))) -> Catalog:
    base = principal.directory(root, relative)
    params = MossConfig.schema()
    candidate = {key: val["default"] for key, val in params["properties"].items() if "default" in val}
    components, missing = {}, []
    for field, directory, stem in (
        ("pretrained_model_name_or_path", "transformer", "diffusion_pytorch_model"),
        ("text_encoder", "text_encoder", "model"), ("vae", "vae", "diffusion_pytorch_model"),
        ("tokenizer_cache_dir", "tokenizer", None),
    ):
        try:
            folder = principal.directory(root, str((base / directory).relative_to(principal.roots[root])))
        except HTTPException:
            missing.append(field)
            continue
        files = _weights(folder, stem) if stem else [folder / "tokenizer.json", folder / "tokenizer_config.json"]
        if not files:
            missing.append(field)
            continue
        absent = [f.name for f in files if not _regular(f)]
        components[field] = {"files": [p.name for p in files], "missing": absent}
        if absent:
            missing.append(field)
        else:
            candidate[field] = str(files[0] if stem else folder)
    return Catalog(parameters=params, candidate=candidate, components=components, missing=missing,
                   constraints={"resolution": {"multipleOf": 16, "range": ["min_bucket_reso", "max_bucket_reso"]},
                                "requires": {"cache_latents_to_disk": "cache_latents",
                                             "cache_text_encoder_outputs_to_disk": "cache_text_encoder_outputs"},
                                "max_train_steps": {"bounds": ["sample_every_n_steps", "save_every_n_steps"]},
                                "preview_prompt": {"forbidden": ["--"]}})
