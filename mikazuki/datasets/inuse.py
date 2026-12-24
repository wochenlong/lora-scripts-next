from __future__ import annotations

from pathlib import Path

from mikazuki.datasets import leases
from mikazuki.datasets.root import get_datasets_root, resolve_root
from mikazuki.tasks import tm
from mikazuki.utils.task_insights import _load_toml, resolve_task_config

ACTIVE_STATUSES = {"CREATED", "RUNNING", "QUEUED"}
DIR_KEYS = ("train_data_dir", "reg_data_dir", "output_data_dir", "dataset_base_path", "source_image_dir", "src")
ARRAY_DIR_KEYS = ("input_data_dirs", "control_data_dirs")


def _iter_dir_values(value) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in value.splitlines() if part.strip()]
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _referenced_dataset_dirs(config: dict):
    ref = str(config.get("dataset_config") or "").strip()
    if not ref:
        return
    try:
        data = _load_toml(resolve_root(ref))
    except Exception:
        return
    for dataset in data.get("datasets") or []:
        if not isinstance(dataset, dict):
            continue
        image_directory = str(dataset.get("image_directory") or "").strip()
        if image_directory:
            yield image_directory
        for subset in dataset.get("subsets") or []:
            if not isinstance(subset, dict):
                continue
            image_dir = str(subset.get("image_dir") or "").strip()
            if image_dir:
                yield image_dir


def _config_dirs(config: dict):
    for key in DIR_KEYS:
        yield from _iter_dir_values(config.get(key))
    for key in ARRAY_DIR_KEYS:
        yield from _iter_dir_values(config.get(key))
    yield from _referenced_dataset_dirs(config)


def training_paths(metadata):
    return [resolve_root(raw) for raw in _config_dirs(resolve_task_config(metadata))]


def _holders():
    for owner, task, paths in leases.active():
        if task is not None:
            for path in paths:
                yield owner, task, path
    # Keep compatibility with locally registered tasks without a lease.
    for task in tm.dump():
        if task["status"] not in ACTIVE_STATUSES:
            continue
        for path in training_paths(task["metadata"]):
            yield "local", task.get("id"), path


def datasets_in_use(root: Path | None = None) -> set[str]:
    root = (root or get_datasets_root()).resolve()
    in_use: set[str] = set()
    for _, _, path in _holders():
        if root.is_relative_to(path):
            if root.is_dir():
                in_use.update(p.name for p in root.iterdir() if not p.name.startswith(".") and p.is_dir())
        elif path.is_relative_to(root):
            name = path.relative_to(root).parts[0]
            if not name.startswith("."):
                in_use.add(name)
    return in_use


def ensure_dataset_not_in_use(name: str) -> None:
    _check((get_datasets_root() / name).resolve())


def _check(path):
    for owner, task, held in _holders():
        if leases.overlaps(path, held):
            raise leases.DatasetBusy(owner, task)


def ensure_path_not_in_use(raw_path: str) -> None:
    try:
        path = resolve_root(raw_path)
    except (OSError, ValueError):
        return
    root = get_datasets_root().resolve()
    if path.is_relative_to(root) and path != root:
        path = root / path.relative_to(root).parts[0]
    _check(path)
