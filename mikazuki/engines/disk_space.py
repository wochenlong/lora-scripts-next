"""Check the destination volume before writing or removing an environment."""
import shutil
from pathlib import Path

MIB = 1024**2


def available(path):
    directory = Path(path).absolute()
    try:
        while not directory.exists() and directory.parent != directory:
            directory = directory.parent
        return shutil.disk_usage(directory).free
    except OSError:
        # Some network filesystems do not report a usable quota.
        return None


def require_install_space(path, *, existing=False):
    # A small repair may reuse all of torch. Do not demand a full second copy.
    minimum = (512 if existing else 4096) * MIB
    free = available(path)
    if free is not None and free < minimum:
        raise ValueError(
            f"引擎安装盘空间不足，至少需预留 {minimum // MIB} MiB，"
            f"当前可用 {free // MIB} MiB。请清理后重试。"
        )
