import re
from pathlib import Path

from .extension_state import read_status, audit_main_env_python
from .environment import audit_python, moss_stack_error


class MossCheckError(ValueError):
    def __init__(self, code, field, message, suggestion):
        super().__init__(message)
        self.data = {"ok": False, "errors": [message], "code": code,
                     "field": field, "suggestion": suggestion}


def _require_file(path, field, label):
    try:
        present = path.is_file() and path.stat().st_size > 0
    except (OSError, ValueError):
        present = False
    if not present:
        raise MossCheckError("MOSS_FILE_MISSING", field, f"{label} 文件缺失或为空：{path.name}",
                             "检查对应本地文件是否完整，并重新选择路径。")


def check_moss_target(config, audit):
    """Validate local components before dataset organization, without loading weights."""
    error = moss_stack_error(audit)
    if error:
        raise MossCheckError("MOSS_STACK_INCOMPATIBLE", "transformers", error,
                             "请选择支持 Qwen3.5 的 Kohya 环境，或在引擎管理中修复。")
    normalized = {}
    for field, label in (
        ("pretrained_model_name_or_path", "MOSS-Image DiT"),
        ("text_encoder", "Qwen3.5 文本编码器"),
        ("vae", "FLUX.2 VAE"),
        ("tokenizer_cache_dir", "Tokenizer 目录"),
    ):
        value = config.get(field)
        if not isinstance(value, str) or not value.strip():
            raise MossCheckError("MOSS_COMPONENT_REQUIRED", field, f"缺少 {label} ({field})。",
                                 "请填写对应的本地路径。")
        normalized[field] = value.strip()
        path = Path(normalized[field])
        if field == "tokenizer_cache_dir":
            for filename in ("tokenizer_config.json", "tokenizer.json"):
                _require_file(path / filename, field, label)
            continue
        _require_file(path, field, label)
        # Mirror sd-scripts get_split_weight_filenames without importing torch.
        split = re.fullmatch(r"(.*?)(\d+)-of-(\d+)\.safetensors", path.name)
        if split and field != "vae":
            prefix, index, total = split.groups()
            if index != "00001" or len(total) != 5 or int(total) == 0:
                raise MossCheckError("MOSS_SHARD_INVALID", field, f"{label} 分片编号无效。",
                                     "请选择 00001-of-xxxxx.safetensors 首分片。")
            for i in range(2, int(total) + 1):
                _require_file(path.with_name(f"{prefix}{i:05d}-of-{total}.safetensors"), field, label)
    return normalized


def check_runtime(runtime):
    status = read_status(runtime)
    if status["state"] != "ready":
        raise ValueError("kohya (sd-scripts) 环境未就绪，请到训练引擎管理中安装或修复。")
    # Explicit preflight always re-audits the selected interpreter live; the
    # status-poll audit cache may be stale by the time a run is submitted.
    if status["facts"].get("mode") == "main_env":
        audit = audit_main_env_python(status["runtime"]["python"])
    else:
        audit = audit_python(status["runtime"]["python"])
    if not audit["ok"]:
        raise ValueError("kohya 环境检查失败: " + "; ".join(audit["errors"]))
    return audit


def check_preflight(runtime, config):
    if not isinstance(config, dict):
        raise ValueError("预检参数必须是 JSON 对象。")
    audit = check_runtime(runtime)
    if config.get("model_train_type") == "moss-image-lora":
        check_moss_target(config, audit)
