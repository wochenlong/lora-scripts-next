"""共享本地模型目录与固定版本的 llama.cpp 运行时。"""
from __future__ import annotations

import hashlib
import json
import platform
import re
from dataclasses import dataclass
from pathlib import PureWindowsPath

ASSET_ID = "qwen3.5-2b-local"
REVISION = "f6d5376be1edb4d416d56da11e5397a961aca8ae"
REPOSITORY = "unsloth/Qwen3.5-2B-GGUF"
FILES = (
    ("Qwen3.5-2B-Q4_K_M.gguf", 1280835840, "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"),
    ("mmproj-F16.gguf", 668227264, "7035e9cb8d7c6a9681d07eef9a364783e86ea4cd73faab2eabb4f43a101830c7"),
)
RUNTIME_VERSION = "b11327"
RUNTIME_FILENAME = "llama-b11327-bin-win-cpu-x64.zip"
RUNTIME_SIZE = 19275534
RUNTIME_SHA256 = "4ac11772e7f9a313346ff2f4212b0608dd181130df81b9070cef377102faba8f"
EXECUTABLE_SHA256 = "32d43779061d318ab36d0cf8156f314f81ac7e5b805298b7fe9facf3cf0cc82d"
RUNTIME_URL = f"https://github.com/ggml-org/llama.cpp/releases/download/{RUNTIME_VERSION}/{RUNTIME_FILENAME}"
CAPABILITIES = ("text", "vision")
LANGUAGES = ("en", "zh-CN")


def platform_supported():
    return platform.system() == "Windows" and platform.machine().lower() in {"amd64", "x86_64"}


@dataclass(frozen=True)
class Model:
    id: str
    name: str
    repository: str
    revision: str
    files: tuple

    @property
    def capabilities(self):
        return CAPABILITIES if len(self.files) == 2 else ("text",)

    def summary(self):
        return {"id": self.id, "name": self.name, "repository": self.repository,
                "revision": self.revision, "files": self.files, "capabilities": list(self.capabilities),
                "size_bytes": sum(item[1] for item in self.files)}


DEFAULT = Model(ASSET_ID, "Qwen3.5-2B", REPOSITORY, REVISION, FILES)
BUILTINS = (
    DEFAULT,
    Model("qwen3.5-0.8b-vl-local", "Qwen3.5-0.8B", "unsloth/Qwen3.5-0.8B-GGUF",
          "6ab461498e2023f6e3c1baea90a8f0fe38ab64d0", (
              ("Qwen3.5-0.8B-Q4_K_M.gguf", 532517120, "bd258782e35f7f458f8aced1adc053e6e92e89bc735ba3be89d38a06121dc517"),
              ("mmproj-F16.gguf", 204987232, "56e4c6cfe73b0c82e3e82bc518d7591997e61d81f723fc41a586f4fa69ea2453"))),
    Model("qwen3.5-4b-local", "Qwen3.5-4B", "unsloth/Qwen3.5-4B-GGUF",
          "e87f176479d0855a907a41277aca2f8ee7a09523", (
              ("Qwen3.5-4B-Q4_K_M.gguf", 2740937888, "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"),
              ("mmproj-F16.gguf", 672423616, "cd88edcf8d031894960bb0c9c5b9b7e1fea6ebee02b9f7ce925a00d12891f864"))),
    Model("qwen3-vl-2b-instruct-local", "Qwen3-VL-2B Instruct", "unsloth/Qwen3-VL-2B-Instruct-GGUF",
          "8dcb98e52a1d1d02dce9249e5ab15bae8121c666", (
              ("Qwen3-VL-2B-Instruct-Q4_K_M.gguf", 1107410624, "858fcf2a39dc73b26dd86592cb0a5f949b59d1edb365d1dea98e46b02e955e56"),
              ("mmproj-F16.gguf", 819395232, "cd5a851d3928697fa1bd76d459d2cc409b6cf40c9d9682b2f5c8e7c6a9f9630f"))),
)


def valid_repository(repo):
    return isinstance(repo, str) and re.fullmatch(r"[A-Za-z0-9_-][\w.-]{0,95}/[A-Za-z0-9_-][\w.-]{0,95}", repo, re.ASCII)


def gguf_file(name, size, sha):
    # Only complete single-file models, never paths, split shards or executables.
    if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.+-]{0,105}\.gguf", name, re.I)
            or PureWindowsPath(name).is_reserved() or re.search(r"-\d+-of-\d+\.gguf$", name, re.I)
            or type(size) is not int or not 0 < size <= 128 * 1024**3
            or not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha)):
        raise ValueError("invalid GGUF artifact")
    return name, size, sha


def custom_model(repository, revision, files):
    if not valid_repository(repository) or not re.fullmatch("[0-9a-f]{40}", revision) or len(files) not in (1, 2):
        raise ValueError("invalid model metadata")
    files = tuple(gguf_file(*item) for item in files)
    for index, (name, _, _) in enumerate(files):
        if ("mmproj" in name.lower()) != bool(index):
            raise ValueError("invalid projector selection")
    for known in BUILTINS:
        if (repository, revision, files) == (known.repository, known.revision, known.files):
            return known
    digest = hashlib.sha256(json.dumps([repository, revision, files]).encode()).hexdigest()[:24]
    return Model("gguf-" + digest, files[0][0][:-5], repository, revision, files)


def manifest(model=DEFAULT):
    ASSET_ID, REPOSITORY, REVISION, FILES = model.id, model.repository, model.revision, model.files
    return {
        "id": ASSET_ID, "model": FILES[0][0], "mmproj": FILES[1][0] if len(FILES) > 1 else None, "source": REPOSITORY,
        "revision": REVISION, "license": "Apache-2.0" if model in BUILTINS else None, "quantization_publisher": REPOSITORY.split("/")[0],
        "files": [{"name": name, "size_bytes": size, "sha256": sha,
                   "url": f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{name}"} for name, size, sha in FILES],
        "capabilities": list(model.capabilities), "languages": list(LANGUAGES),
        "estimated_download_bytes": sum(size for _, size, _ in FILES) + RUNTIME_SIZE,
        "estimated_peak_rss_bytes": None,
        "runtime": f"llama.cpp {RUNTIME_VERSION}",
        "runtime_package": {"filename": RUNTIME_FILENAME, "size_bytes": RUNTIME_SIZE, "sha256": RUNTIME_SHA256,
                            "executable_sha256": EXECUTABLE_SHA256, "url": RUNTIME_URL, "platform": "windows-x64-cpu"},
        "supported": platform_supported(),
        "notes": "安装后按模型能力执行本地诊断。一键安装支持 Windows x64 CPU。",
    }


def model_fingerprint():
    payload = {"asset_id": ASSET_ID, "revision": REVISION, "files": FILES,
               "runtime": RUNTIME_VERSION, "runtime_sha256": RUNTIME_SHA256}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
