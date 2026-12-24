"""Local MOSS SFT / Kohya plans. No caller-supplied argv, Python, TOML or prompt files."""
import hashlib
import json
import os
import re
import secrets
import stat
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from mikazuki import agent_access, process
from mikazuki.app.train_submit import sanitize_config, toml
from mikazuki.datasets import leases
from mikazuki.engines.kohya.extension_state import read_status
from mikazuki.engines.kohya.preflight import MossCheckError
from mikazuki.engines.kohya.run import TRAINER_MAPPING, prepare_moss_config
from mikazuki.engines.kohya.settings import runtime
from mikazuki.utils.train_utils import build_sample_prompt_line

router = APIRouter(prefix="/agent", tags=["agent"])
engine_router = APIRouter()
_authorize = agent_access.require_scope("training.start")
_KIND = "moss-image-lora"
_IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


class PlanRequest(BaseModel):
    config: dict

    class Config:
        extra = "forbid"


class TrainingPlan(BaseModel):
    plan_id: str | None = None
    engine: str
    model_train_type: str
    config: dict
    dataset: dict
    model_version: str
    engine_version: str
    estimated_steps: int
    sampling: str | None
    command: list[str]


def _digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def _invalid(field):
    raise HTTPException(422, {"code": "INVALID_CONFIG", "field": field})


def _directory(principal, path, write=False):
    for i, root in enumerate(principal.roots):
        if path.is_relative_to(root):
            return principal.directory(i, path.relative_to(root).as_posix(), write=write)
    raise HTTPException(403, {"code": "DIRECTORY_DENIED"})


def _regular(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & 0x400):
        raise HTTPException(403, {"code": "UNSAFE_FILE"})
    return info.st_size, info.st_mtime_ns


def _dataset(principal, path, *, config):
    # Disk caches are written beside images. A read-only grant is insufficient.
    _directory(principal, path, write=True)
    rows, count, total = [], 0, 0
    for folder in sorted(path.iterdir()):
        match = re.fullmatch(r"([1-9][0-9]{0,4})_.+", folder.name)
        if not match:
            _invalid("train_data_dir")
        _directory(principal, folder)
        images, labels = set(), set()
        for file in sorted(folder.iterdir()):
            _regular(file)
            suffix = file.suffix.lower()
            if re.fullmatch(r".+_(?:[0-9]+x[0-9]+_moss|moss_te)\.npz", file.name):
                # Never consume unverified on-disk caches from a prior run.
                config["cache_latents_to_disk"] = False
                config["cache_text_encoder_outputs_to_disk"] = False
                continue
            if suffix in _IMAGES and file.stem not in images:
                images.add(file.stem)
            elif suffix == ".txt" and file.read_text(encoding="utf-8").strip():
                labels.add(file.stem)
            else:
                _invalid("train_data_dir")
            rows.append((folder.name, file.name, hashlib.sha256(file.read_bytes()).hexdigest()))
        if not images or images != labels:
            _invalid("train_data_dir")
        count += len(images)
        total += len(images) * int(match[1])
    if not count:
        _invalid("train_data_dir")
    return dict(version=_digest(rows), images=count, repeated_images=total)


def _models(principal, config):
    files = []
    for key in ("pretrained_model_name_or_path", "text_encoder", "vae"):
        path = Path(config[key])
        _directory(principal, path.parent)
        if path.suffix != ".safetensors" or ":" in path.name:
            _invalid(key)
        files.append(path)
        match = re.fullmatch(r"(.*?)00001-of-(\d{5})\.safetensors", path.name)
        if match:
            if int(match[2]) > 256:
                _invalid(key)
            files.extend(path.with_name(f"{match[1]}{i:05d}-of-{match[2]}.safetensors")
                         for i in range(2, int(match[2]) + 1))
    tokenizer = _directory(principal, Path(config["tokenizer_cache_dir"]))
    files.extend(sorted(tokenizer.iterdir()))
    # Do not read full multi-GB weights during discovery.
    return _digest([(str(path), _regular(path)) for path in files])


def _new_directory(principal, path, field):
    _directory(principal, path.parent, write=True)
    if (not re.fullmatch(r"[\w.-]{1,120}", path.name) or path.name.endswith(".")
            or path.is_reserved() or os.path.lexists(path)):
        _invalid(field)


def _sampling(config):
    positive = config.pop("preview_prompt", "")
    cfg = config.pop("preview_cfg", None)
    steps = config.pop("preview_steps", None)
    if not config["enable_preview"]:
        config.pop("sample_every_n_steps", None)
        return None
    if (not positive.strip() or positive.lstrip().startswith("#") or "--" in positive
            or not positive.isprintable() or not steps or cfg is None or not config.get("sample_every_n_steps")):
        _invalid("preview_prompt")
    width, height = map(int, config["resolution"].split(","))
    return build_sample_prompt_line(positive, "blurry, watermark", width=width, height=height,
                                    cfg=cfg, steps=steps, seed=config["seed"])


def _validate(config):
    from mikazuki.agent_catalog import validate_config
    return validate_config(dict(config))


def _build(principal, config):
    principal.require("training.start")
    principal.require("datasets.read")
    principal.require("datasets.write")
    try:
        config = _validate(config)
        if not re.fullmatch(r"[\w.-]{1,120}", config["output_name"]) or config["output_name"].endswith("."):
            _invalid("output_name")
        for field in ("output_dir", "logging_dir"):
            _new_directory(principal, Path(config[field]), field)
        if Path(config["output_dir"]) == Path(config["logging_dir"]):
            _invalid("logging_dir")
        for field in ("output_dir", "logging_dir"):
            if any(Path(config[field]).is_relative_to(Path(config[source]))
                   for source in ("train_data_dir", "tokenizer_cache_dir")):
                _invalid(field)
        if os.name != "nt" and any("\\" in v for v in config.values() if isinstance(v, str)):
            _invalid("config")
        model_version = _models(principal, config)
        dataset = _dataset(principal, Path(config["train_data_dir"]), config=config)
        sampling = _sampling(config)
        sanitize_config(config)
        steps = config["max_train_steps"]
        precision = config["mixed_precision"]
    except (ValueError, KeyError, OSError, TypeError):
        _invalid("config")
    try:
        status = read_status(runtime())
        if status["state"] != "ready":
            raise ValueError
        prepare_moss_config(config, status)
        executable = status["runtime"]["python"]
        interpreter = Path(executable).stat()
        script = Path(TRAINER_MAPPING[_KIND])
        vendor = Path(__file__).resolve().parents[1] / "vendor" / "sd-scripts"
        sources = [vendor / name for name in ("train_network.py", "moss_image_train_network.py")]
        sources.extend(sorted((vendor / "library").glob("*.py")))
        engine_version = _digest([status["facts"].get("fingerprint"), status["facts"].get("audit"),
                                  executable, interpreter.st_size, interpreter.st_mtime_ns,
                                  [(p.name, hashlib.sha256(p.read_bytes()).hexdigest()) for p in sources],
                                  hashlib.sha256(script.read_bytes()).hexdigest()])
    except MossCheckError as exc:
        raise HTTPException(409 if exc.data["field"] == "transformers" else 422, exc.data) from exc
    except (OSError, ValueError, KeyError):
        raise HTTPException(409, {"code": "ENGINE_NOT_READY"})
    threads = 8 if dataset["images"] >= 200 else 2
    args, _, _ = process.build_accelerate_train_command(
        trainer_file=TRAINER_MAPPING[_KIND], toml_path="{config_file}", cpu_threads=threads,
        python_executable=executable, planned_precision=precision)
    return dict(engine="kohya", model_train_type=_KIND, config=config, dataset=dataset,
                model_version=model_version, engine_version=engine_version, estimated_steps=steps,
                sampling=sampling, command=args)


def _plan_id(principal, nonce, prepared):
    return _digest([agent_access.INSTANCE_ID, principal.client_id, sorted(principal.scopes),
                    list(map(str, principal.roots)), nonce, prepared])


def _storage(principal):
    return agent_access._ROOT / "plans" / principal.client_id


def _public(prepared, plan_id=None):
    # Hide installation paths; only the server resolves these placeholders.
    result = TrainingPlan(plan_id=plan_id, **prepared)
    result.command[:2] = ["{kohya_python}", "{accelerate_launcher}"]
    return result


def _tool(name):
    return dict(agent_tool=name, agent_scope="training.start",
                agent_requires=["datasets.read", "datasets.write"], agent_output=TrainingPlan.schema())


@engine_router.post("/engines/kohya/dry-run")
@router.post("/training/dry-run", openapi_extra=_tool("dry_run_training"))
def dry_run_training(body: PlanRequest, principal=Depends(_authorize)) -> TrainingPlan:
    return _public(_build(principal, body.config))


@router.post("/training/plan", openapi_extra=_tool("plan_training"))
def plan_training(body: PlanRequest, principal=Depends(_authorize)) -> TrainingPlan:
    prepared = _build(principal, body.config)
    return save_plan(principal, prepared, body.config)


def save_plan(principal, prepared, config):
    nonce = secrets.token_hex(16)
    plan_id = _plan_id(principal, nonce, prepared)
    directory = _storage(principal)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    agent_access._safe_root(directory)
    with (directory / plan_id).open("x", encoding="utf-8") as stream:
        json.dump(dict(config=config, nonce=nonce, checkpoint=prepared.get("checkpoint"), dataset=prepared["dataset"],
                       model_version=prepared["model_version"], engine_version=prepared["engine_version"]), stream)
    return _public(prepared, plan_id)


def revalidate_plan(principal, plan_id):
    try:
        if not re.fullmatch(r"[0-9a-f]{64}", plan_id):
            raise ValueError
        file = agent_access._safe_root(_storage(principal)) / plan_id
        _regular(file)
        record = json.loads(file.read_text(encoding="utf-8"))
        checkpoint = record.get("checkpoint")
        prepared = _build(principal, record["config"])
        if checkpoint:
            from mikazuki.agent_resume import bind_checkpoint
            bind_checkpoint(principal, prepared, checkpoint)
        if _plan_id(principal, record["nonce"], prepared) == plan_id:
            return dict(plan_id=plan_id, **prepared)
    except (ValueError, OSError, KeyError, TypeError, HTTPException):
        pass
    raise HTTPException(409, {"code": "PLAN_STALE"})


def execute_plan(principal, validated):
    """Execute a server-revalidated plan. HTTP callers cannot supply argv."""
    principal.require("training.start")
    path = Path(validated["config"]["train_data_dir"])
    # Hold a shared lease from the final dataset check through TaskManager's own reservation.
    try:
        token = leases.acquire([path], task_id="admission-" + secrets.token_hex(16))
    except leases.DatasetBusy as exc:
        from mikazuki.agent_submissions import AdmissionBusy
        raise AdmissionBusy(409, exc.detail) from exc
    try:
        try:
            effective = validated["config"].copy()
            if (_dataset(principal, path, config=effective) != validated["dataset"]
                    or effective != validated["config"]
                    or _models(principal, validated["config"]) != validated["model_version"]):
                raise ValueError
        except (ValueError, OSError, HTTPException):
            raise HTTPException(409, {"code": "PLAN_STALE"})
        return _launch(principal, validated)
    finally:
        leases.release(token)


def _launch(principal, validated):
    config = validated["config"].copy()
    if validated.get("checkpoint"):
        from mikazuki.agent_resume import bind_checkpoint
        approved = bind_checkpoint(principal, validated, validated["checkpoint"])
        config.update(resume=approved.as_posix(), skip_until_initial_step=True)
    for key in ("output_dir", "logging_dir"):
        path = Path(config[key])
        _new_directory(principal, path, key)
        path.mkdir()
    target = agent_access._safe_root(_storage(principal)) / validated["plan_id"]
    if validated["sampling"]:
        prompt = target.with_suffix(".txt")
        with prompt.open("x", encoding="utf-8") as stream:
            stream.write(validated["sampling"] + "\n")
        config["sample_prompts"] = prompt.as_posix()
    toml_file = target.with_suffix(".toml")
    with toml_file.open("x", encoding="utf-8") as stream:
        stream.write(toml.dumps(config))
    args = validated["command"]
    response = process.run_train(
        str(toml_file), TRAINER_MAPPING[_KIND], None, 8 if validated["dataset"]["images"] >= 200 else 2,
        metadata={"train_type": _KIND, "output_name": config["output_name"], "plan_id": validated["plan_id"]},
        python_executable=args[0])
    return response.data["task_id"]
