"""Asset checks that do not import the ML runtime."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from mikazuki.engines import disk_space
from mikazuki.engines.moss.comfy import (
    materialize_comfy_encoders,
    validate_comfy_components,
)

from .adapter import adapt_config


def _has_tensors(path: Path) -> bool:
    # KVault stores both tensor blobs (t:) and separate length records (m:).
    # Avoid creating a database, journal or shared-memory file while probing.
    uri = path.resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        return db.execute(
            "SELECT 1 FROM kv WHERE key >= ? AND key < ? AND length(value) > 0 LIMIT 1",
            (b"t:", b"t;"),
        ).fetchone() is not None


def _cache_dir(values, dataset):
    # Mirror kohakumoss_data.config._default_cache_dir, including dotted paths.
    root = dataset.parent if dataset.suffix or "*" in str(dataset) else dataset
    return Path(values.get("CACHE_DIR") or root / "cache")


def _check_offline_cache(values, dataset, errors):
    directory = _cache_dir(values, dataset)
    for field, kind, label, knobs in (
        ("latent_cache", "latents", "图像", ("resolution_mode", "target_area")),
        ("text_cache", "text", "文本", ("caption", "seed")),
    ):
        if values[field.upper()] != "offline":
            continue
        hint = f"请将 {field} 改为 online 在本机生成缓存，或按当前参数预先构建缓存。"
        try:
            settings = directory / f"{kind}.settings.json"
            if not settings.is_file():
                raise ValueError(f"缺少 {settings.name}")
            builds = json.loads(settings.read_text(encoding="utf-8"))
            if not isinstance(builds, list) or not builds or not all(isinstance(b, dict) for b in builds):
                raise ValueError(f"{settings.name} 没有有效的构建记录")
            expected = {key: values[key.upper()] for key in (*knobs, "cache_dtype")}
            # The adapter uses tuples for CAPTION.keep. JSON records them as lists.
            expected = json.loads(json.dumps(expected))
            if not any(all(b.get(k) == v for k, v in expected.items()) for b in builds):
                raise ValueError("构建参数不匹配，请核对 " + ", ".join(expected))
            stores = [directory / f"{kind}.db", *directory.glob(f"{kind}.r*.kv")]
            if not any(p.is_file() and _has_tensors(p) for p in stores):
                raise ValueError("没有可用的缓存张量")
        except (OSError, ValueError, sqlite3.Error) as exc:
            errors.append(f"{label}离线缓存不可用（{directory}）：{exc}。{hint}")


def check_inputs(adapted, *, materialize: bool = True):
    values = adapted.values
    errors = []
    weights = Path(values["WEIGHTS"])
    dataset = Path(values["DATASETS"][0]["path"])
    output = Path(values["OUTPUT_DIR"])
    if dataset.is_dir():
        _check_offline_cache(values, dataset, errors)
    facts = {
        "weights": str(weights),
        "dataset": str(dataset),
        "output_dir": str(output),
        "total_steps": values["STEPS"],
        "model_input_mode": adapted.model_input_mode,
    }

    if adapted.model_input_mode == "comfyui_files":
        comfy_paths = dict(adapted.comfy_paths or {})
        variant = values.get("VARIANT", "base")
        if variant == "sft" and not comfy_paths.get("sft_dit_path"):
            comfy_paths["sft_dit_path"] = comfy_paths.get("dit_path", "")
        try:
            comfy_facts = validate_comfy_components(
                comfy_paths,
                model=variant,
                needs_text=True,
                needs_vae=True,
            )
            facts.update(comfy_facts)
            if materialize and not errors and adapted.staging_root:
                resolved = {
                    key: comfy_facts[key]
                    for key in ("text_encoder_path", "vae_path", "tokenizer_path")
                }
                staging = materialize_comfy_encoders(
                    resolved,
                    staging_root=Path(adapted.staging_root),
                )
                facts["staging_root"] = str(staging)
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
    else:
        if not weights.exists():
            errors.append(f"MOSS-Image 权重路径不存在：{weights}")
        elif weights.is_dir():
            if not (weights / "transformer").exists():
                errors.append(f"MOSS-Image 权重目录缺少 transformer/：{weights}")
            te_root = Path(values["TEXT_ENCODER"]) if values.get("TEXT_ENCODER") else weights
            te_dir = te_root / "text_encoder" if (te_root / "text_encoder").exists() else te_root
            vae_root = Path(values["VAE"]) if values.get("VAE") else weights / "vae"
            vae_dir = vae_root / "vae" if (vae_root / "vae").exists() else vae_root
            if not te_dir.exists() or not (te_dir / "config.json").exists():
                errors.append(f"MOSS-Image 权重目录缺少 text_encoder/：{te_root / 'text_encoder'}")
            if not vae_dir.exists() or not (vae_dir / "config.json").exists():
                errors.append(f"MOSS-Image 权重目录缺少 vae/：{vae_dir}")

    if not dataset.is_dir():
        errors.append(f"训练数据集目录不存在：{dataset}")
    else:
        images = [path for path in dataset.rglob("*") if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}]
        if not images:
            errors.append(f"训练数据集未找到图片：{dataset}")

    warnings = list(adapted.warnings)
    if dataset.is_dir() and "online" in (values["LATENT_CACHE"], values["TEXT_CACHE"]):
        directory = _cache_dir(values, dataset)
        free = disk_space.available(directory)
        # Estimates vary with token length and cache reuse. Only block below the safety floor.
        per_image = 0
        if values["LATENT_CACHE"] == "online":
            per_image += int(values["TARGET_AREA"]) // 2
        if values["TEXT_CACHE"] == "online":
            per_image += 2 * disk_space.MIB
        estimate = 128 * disk_space.MIB + len(images) * per_image
        if free is not None and free < estimate:
            message = (f"训练缓存盘空间不足（{directory}），可用 {free // disk_space.MIB} MiB，"
                       f"预计需预留 {estimate // disk_space.MIB} MiB。请清理或修改 cache_dir。")
            (errors if free < 128 * disk_space.MIB else warnings).append(message)

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "facts": facts,
    }


def run_preflight(config, runtime, *, materialize: bool = False):
    return check_inputs(adapt_config(config, runtime), materialize=materialize)
