"""Owned dataset copies with staged local tagging. Originals are read-only."""
from __future__ import annotations

import json
import re
import secrets
import shutil
import stat
from pathlib import Path
from threading import RLock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from PIL import Image
from pydantic import BaseModel, Field

from mikazuki import agent_access
from mikazuki.agent_job_origin import agent_job_origin
from mikazuki.dataset_editor import IMAGE_EXTENSIONS
from mikazuki.datasets import leases
from mikazuki.tagger.caption_job import caption_job_manager as manager, caption_sha256
from mikazuki.tagger.caption_maintenance import rollback_job

router = APIRouter(prefix="/agent", tags=["external-agent"])
_read = Depends(agent_access.require_scope("datasets.read"))
_write = Depends(agent_access.require_scope("datasets.write"))
_lock = RLock()
_SUBSET = re.compile(r"([1-9]\d{0,5})_[\w.-]{1,96}")


def _tool(name, write=False, **fields):
    return {"agent_tool": name, "agent_scope": "datasets.write" if write else "datasets.read",
            "agent_requires": ["datasets.read"] if write else [],
            "agent_output": {"type": "object", "properties": {k: {"type": v} for k, v in fields.items()}}}


class Source(BaseModel):
    source_root: int = Field(ge=0)
    source: str = "."
    files: list[str] | None = Field(None, min_items=1)

    class Config:
        extra = "forbid"


class Preparation(Source):
    target_root: int = Field(ge=0)
    subset: str | None = None


class TagOptions(BaseModel):
    mode: Literal["tag"] = "tag"
    runtime: Literal["local"] = "local"
    model_id: Literal["wd14-convnextv2-v2"] = "wd14-convnextv2-v2"
    threshold: float = Field(0.35, ge=0, le=1)
    character_threshold: float = Field(0.6, ge=0, le=1)
    additional_tags: str = Field("", max_length=1024)

    class Config:
        extra = "forbid"


def _regular(path):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & 0x400 or not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1 or path.resolve(strict=True) != path.absolute()):
        raise HTTPException(403, "unsafe_file")
    return path


def _hash(path):
    if path.is_symlink() or path.exists():
        return caption_sha256(_regular(path))
    return None


def _scan(root, files=None):
    requested = set(files or [])
    if len(requested) != len(files or []):
        raise HTTPException(422, "duplicate_selection")
    subsets, issues, seen, pairs = {}, [], set(), []
    pending = [root]
    while pending:
        directory = pending.pop()
        for path in sorted(directory.iterdir()):
            if path.name.startswith("."):
                continue
            rel = path.relative_to(root).as_posix()
            if path.is_dir():
                if not requested or any(x.startswith(rel + "/") for x in requested):
                    pending.append(agent_access._safe_root(path))
                continue
            if path.suffix.lower() not in IMAGE_EXTENSIONS or (files and rel not in requested):
                continue
            requested.discard(rel)
            _regular(path)
            folder = directory.relative_to(root).as_posix()
            match = _SUBSET.fullmatch(directory.name) if directory != root else None
            subset = subsets.setdefault(folder, {"path": folder, "repeats": int(match[1]) if match else 1,
                                                 "images": 0, "paired": 0})
            subset["images"] += 1
            target = path.with_suffix(".txt")
            key = str(target).casefold()
            if key in seen:
                issues.append({"file": rel, "code": "duplicate_stem"})
            seen.add(key)
            try:
                with Image.open(path) as image:
                    image.load()
            except (OSError, ValueError, Image.DecompressionBombError):
                issues.append({"file": rel, "code": "bad_image"})
            before = _hash(target)
            if before is None or not target.stat().st_size:
                issues.append({"file": rel, "code": "missing_caption"})
            else:
                subset["paired"] += 1
            pairs.append({"image": rel, "caption": target.relative_to(root).as_posix(),
                          "image_sha256": _hash(path), "caption_sha256": before})
    if requested:
        raise HTTPException(422, "invalid_selection")
    return dict(subsets=list(subsets.values()), pairs=pairs, issues=issues)


@router.post("/datasets/inspect", openapi_extra=_tool("inspect_dataset", subsets="array", pairs="array", issues="array"))
def inspect_dataset(req: Source, principal=_read):
    try:
        return _scan(principal.directory(req.source_root, req.source), req.files)
    except (ValueError, OSError):
        raise HTTPException(403, "unsafe_dataset") from None


def _record(principal, key):
    if not re.fullmatch("[0-9a-f]{32}", key):
        raise HTTPException(404, "preparation_not_found")
    store = agent_access._ROOT / "preparations" / principal.client_id
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    return agent_access._safe_root(store) / key


def _save(principal, state):
    path = _record(principal, state["id"])
    tmp = path.with_suffix("." + secrets.token_hex(8))
    with tmp.open("x", encoding="utf8") as stream:
        json.dump(state, stream)
    tmp.replace(path)


def _load(principal, key, write=False):
    principal.require("datasets.read")
    record = _record(principal, key)
    if not record.exists():
        raise HTTPException(404, "preparation_not_found")
    state = json.loads(_regular(record).read_text(encoding="utf8"))
    root = principal.directory(state["target_root"], state["relative"], write=write)
    if str(root) != state["path"]:
        raise HTTPException(409, "directory_changed")
    return state, root


def _report(state, root, principal):
    try:
        src = principal.directory(state["source_root"], state["source"])
        unchanged = all(_hash(src / pair[k]) == pair[k + "_sha256"]
                        for pair in state["originals"] for k in ("image", "caption"))
        result = _scan(root)
    except (OSError, ValueError):
        raise HTTPException(409, "dataset_changed") from None
    if {p["image"]: p["image_sha256"] for p in result["pairs"]} != state["images"]:
        raise HTTPException(409, "copy_changed")
    pairs = {p["image"]: p for p in result["pairs"]}
    for job in state["jobs"]:
        detail = manager.detail(job["job_id"])
        for item in (detail or {}).get("report", {}).get("items", []):
            pair = pairs[job["images"][item["index"]]]
            pair["status"] = item["status"]
            if item["status"] == "written" and item["after_hash"] == pair["caption_sha256"]:
                pair["tags"] = item.get("tags", [])
            elif item["status"] == "error":
                pair["error"] = item.get("code", "caption_failed")
    return dict(id=state["id"], path=str(root), relative=state["relative"], originals_unchanged=unchanged,
                jobs=state["jobs"], **result)


_FIELDS = dict(id="string", path="string", relative="string", originals_unchanged="boolean",
               subsets="array", pairs="array", issues="array", jobs="array")


@router.post("/preparations", openapi_extra=_tool("prepare_dataset", True, **_FIELDS))
def prepare(req: Preparation, principal=_write):
    principal.require("datasets.read")
    source = principal.directory(req.source_root, req.source)
    destination = principal.directory(req.target_root, write=True)
    if leases.overlaps(source, destination):
        raise HTTPException(422, "separate_target_required")
    if req.subset is not None and (not _SUBSET.fullmatch(req.subset) or req.subset.endswith(".")):
        raise HTTPException(422, "invalid_subset")
    report = inspect_dataset(req, principal)
    if not report["pairs"] or any(i["code"] != "missing_caption" for i in report["issues"]):
        raise HTTPException(422, detail=report)
    key = secrets.token_hex(16)
    root = destination / ("prepared-" + key)
    state = dict(id=key, source_root=req.source_root, source=req.source, target_root=req.target_root,
                 path=str(root), relative=root.name, originals=report["pairs"], images={}, jobs=[])
    with leases.writing(root):
        root.mkdir(mode=0o700)
        try:
            for pair in state["originals"]:
                for field in ("image", "caption"):
                    digest = pair[field + "_sha256"]
                    if digest is None:
                        continue
                    name = Path(pair[field])
                    target = root / (Path(req.subset) / name.name if req.subset else name)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    agent_access._safe_root(target.parent)
                    if target.exists():
                        raise HTTPException(422, "duplicate_destination")
                    with _regular(source / name).open("rb") as src, target.open("xb") as dst:
                        shutil.copyfileobj(src, dst)
                    if _hash(target) != digest:
                        raise HTTPException(409, "source_changed")
                    if field == "image":
                        state["images"][target.relative_to(root).as_posix()] = digest
            result = _report(state, root, principal)
            state["captions"] = {p["image"]: p["caption_sha256"] for p in result["pairs"]}
            if not result["originals_unchanged"]:
                raise HTTPException(409, "source_changed")
            _save(principal, state)
            return result
        except Exception:
            shutil.rmtree(root, ignore_errors=True)
            raise


@router.get("/preparations/{key}", openapi_extra=_tool("get_preparation", **_FIELDS))
def get_preparation(key: str, principal=_read):
    state, root = _load(principal, key)
    return _report(state, root, principal)


def _ready(options):
    from mikazuki.tagger.interrogator import available_interrogators
    from mikazuki.tagger.model_fetch import interrogator_assets_ready

    if not interrogator_assets_ready(available_interrogators[options.model_id], options.model_id):
        raise HTTPException(409, "local_model_required")


def _completed(job):
    detail = manager.detail(job["job_id"])
    if not detail or detail["phase"] not in {"done", "error", "cancelled"}:
        raise HTTPException(409, "job_unavailable_or_busy")
    return detail["report"]["items"]


def _submit(key, action, options, principal):
    with _lock:
        state, root = _load(principal, key, True)
        report = _report(state, root, principal)
        if not report["originals_unchanged"]:
            raise HTTPException(409, "source_changed")
        jobs = state["jobs"]
        remaining = list(state["images"])
        failed = []
        for job in jobs:
            failed = []
            for item in _completed(job):
                rel = job["images"][item["index"]]
                if item["status"] == "written":
                    if _hash((root / rel).with_suffix(".txt")) != item["after_hash"]:
                        raise HTTPException(409, "caption_changed")
                    remaining.remove(rel)
            # Interrupted and not-yet-started inputs may have no report item.
            pending = set(remaining)
            failed = [rel for rel in job["images"] if rel in pending]
        if action == "trial":
            if jobs:
                raise HTTPException(409, "trial_already_submitted")
            state["options"] = options.dict()
            selected = remaining[:1]
        else:
            if not jobs:
                raise HTTPException(409, "trial_required")
            options = TagOptions(**state["options"])
            if action == "batch" and len(state["images"]) == len(remaining):
                raise HTTPException(409, "successful_trial_required")
            selected = failed if action == "retry" else remaining
        if not selected:
            raise HTTPException(409, "no_matching_images")
        expected = {str(root / rel): state["captions"][rel] for rel in selected}
        if any(_hash(Path(path).with_suffix(".txt")) != digest for path, digest in expected.items()):
            raise HTTPException(409, "caption_changed")
        _ready(options)
        payload = dict(options.dict(), path=str(root), interrogator_model=options.model_id,
                       expected_hashes=expected,
                       paths=[str(root / rel) for rel in selected], conflict_action="copy", _agent_copy=True)
        try:
            with agent_job_origin(principal):
                job = manager.start(payload, retry_failed=action == "retry",
                                    parent_job_id=jobs[-1]["job_id"] if action == "retry" else None)
        except RuntimeError:
            raise HTTPException(409, "tagger_unavailable") from None
        jobs.append(dict(job_id=job["job_id"], action=action, images=selected))
        _save(principal, state)
        return dict(job_id=job["job_id"], total=job["total"], mode=job["mode"])


_JOB = dict(job_id="string", total="integer", mode="string")


@router.post("/preparations/{key}/trial", openapi_extra=_tool("trial_tag", True, **_JOB))
def trial(key: str, options: TagOptions, principal=_write):
    return _submit(key, "trial", options, principal)


@router.post("/preparations/{key}/batch", openapi_extra=_tool("batch_tag", True, **_JOB))
def batch(key: str, principal=_write):
    return _submit(key, "batch", None, principal)


@router.post("/preparations/{key}/retry", openapi_extra=_tool("retry_failed_tags", True, **_JOB))
def retry(key: str, principal=_write):
    return _submit(key, "retry", None, principal)


@router.post("/preparations/{key}/rollback", openapi_extra=_tool("rollback_tags", True, results="array"))
def rollback(key: str, principal=_write):
    with _lock:
        state, root = _load(principal, key, True)
        with leases.writing(root):
            _report(state, root, principal)
            try:
                results = [rollback_job(manager, job["job_id"]) for job in reversed(state["jobs"])]
            except (KeyError, RuntimeError):
                raise HTTPException(409, "rollback_unavailable") from None
            if any(r["conflicts"] or any(i["status"] == "unavailable" for i in r["items"]) for r in results):
                raise HTTPException(409, detail=results)
            state["jobs"] = []
            _save(principal, state)
            return {"results": results}
