"""Install pinned upstream sources without a Git client or network."""
import hashlib
from pathlib import Path
import tempfile
import zipfile

from .manifest import UPSTREAM


SHA256 = "54727c68d6a39bc4141c4800707f04800a9805b8d067285fe9c1a1f0922124a8"
MARKER = ".next-trainer-source"


def archive(runtime):
    return runtime.project_root / "vendor" / "kohaku-moss" / "source.zip"


def unpack(runtime):
    path = archive(runtime)
    with path.open("rb") as stream:
        if hashlib.sha256(stream.read()).hexdigest() != SHA256:
            raise ValueError("内置 KohakuMossTrainer 源码损坏，请先修复启动器环境。")
        stream.seek(0)
        with zipfile.ZipFile(stream) as source:
            if source.comment.decode("ascii") != UPSTREAM["commit"]:
                raise ValueError("内置源码版本不匹配。")
            runtime.root.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=runtime.root) as tmp:
                staging = Path(tmp) / "source"
                source.extractall(staging)
                (staging / MARKER).write_text(UPSTREAM["commit"], encoding="ascii")
                if runtime.source.exists():
                    if not (runtime.source / MARKER).is_file():
                        raise ValueError("已有其他源码目录，请使用训练引擎修复功能。")
                    runtime.source.rename(Path(tmp) / "previous")
                try:
                    staging.rename(runtime.source)
                except OSError:
                    if (Path(tmp) / "previous").exists():
                        (Path(tmp) / "previous").rename(runtime.source)
                    raise
