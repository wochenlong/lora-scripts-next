"""Discover public, single-file GGUF artifacts. Download paths and checksums come from HF."""
from __future__ import annotations

import asyncio
import re

import aiohttp

from .model_manifest import custom_model, gguf_file, valid_repository


def parse_catalog(repository, data):
    if not valid_repository(repository) or not isinstance(data, dict):
        raise ValueError("invalid repository")
    revision = data.get("sha")
    if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("missing commit")
    files = []
    for item in data.get("siblings") or []:
        if not isinstance(item, dict) or not isinstance(item.get("lfs"), dict):
            continue
        try:
            files.append(gguf_file(item.get("rfilename"), item.get("size"), item["lfs"].get("sha256")))
        except ValueError:
            continue
    if not any("mmproj" not in file[0].lower() for file in files):
        raise ValueError("no supported GGUF")
    return {"repository": repository, "revision": revision, "files": files}


async def discover(repository):
    if not valid_repository(repository):
        raise ValueError("invalid repository")
    url = f"https://huggingface.co/api/models/{repository}?blobs=true"
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15), trust_env=False) as session:
            async with session.get(url, allow_redirects=False) as response:
                response.raise_for_status()
                return parse_catalog(repository, await response.json())
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        raise ValueError("repository unavailable") from exc


def select_files(catalog, revision, weights, projector):
    if catalog["revision"] != revision:
        raise ValueError("repository changed")
    by_name = {item[0]: item for item in catalog["files"]}
    selected = [by_name[weights]]
    if projector:
        selected.append(by_name[projector])
    return custom_model(catalog["repository"], revision, selected)
