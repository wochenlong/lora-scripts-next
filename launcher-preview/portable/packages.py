"""Pinned Windows wheels. Cache may also be populated offline."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
from urllib.request import Request, urlopen

INDEXES = ("https://pypi.org/simple/", "https://pypi.tuna.tsinghua.edu.cn/simple/")
ROOT = Path(__file__).resolve().parent


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


class Links(HTMLParser):
    def __init__(self, filename):
        super().__init__()
        self.filename = filename
        self.href = None

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag == "a" and href and unquote(urlsplit(href).path.split("/")[-1]) == self.filename:
            self.href = href.split("#")[0]


class SlowMirror(OSError):
    pass


def fetch(url, dest, expected, *, try_faster=False):
    if dest.is_file() and digest(dest) == expected:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    if part.is_file() and digest(part) == expected:
        part.replace(dest)
        return
    offset = part.stat().st_size if part.exists() else 0
    req = Request(url, headers={"Range": f"bytes={offset}-"} if offset else {})
    try:
        with urlopen(req, timeout=30) as response:
            resume = response.status == 206
            if resume and not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                raise ValueError("incorrect download offset")
            remaining = int(response.headers.get("Content-Length", "-1"))
            total = offset + remaining if resume else remaining
            start = last = time.monotonic()
            received = 0
            with part.open("ab" if resume else "wb") as out:
                while block := response.read(262144):
                    out.write(block)
                    received += len(block)
                    now = time.monotonic()
                    if now - last >= 1:
                        last = now
                        size = f"/{total/1e6:.1f}" if total > 0 else ""
                        rate = received / (now - start)
                        speed = f"{rate/1e6:.1f} MB/s" if rate >= 100000 else f"{rate/1024:.1f} KiB/s"
                        print(f"PROGRESS {out.tell()/1e6:.1f}{size} MB  {speed}", flush=True)
                        if try_faster and now - start > 30 and received / (now-start) < 65536 and remaining != len(block):
                            out.flush()
                            if remaining < 0 and digest(part) == expected:
                                break
                            raise SlowMirror("slow mirror")
                    if remaining >= 0:
                        remaining -= len(block)
            if remaining > 0:
                raise OSError("incomplete download")
    except OSError as exc:
        if getattr(exc, "code", None) == 416:
            part.unlink(missing_ok=True)
        raise
    if digest(part) != expected:
        part.unlink()
        raise ValueError(f"SHA256 mismatch: {dest.name}")
    part.replace(dest)


def wheels(lock, cache):
    indexes = list(INDEXES)
    for step, (name, sha) in enumerate(lock.items(), 1):
        print(f"PROGRESS {step}/{len(lock)}", flush=True)
        dest = cache / name
        if dest.is_file() and digest(dest) == sha:
            yield dest
            continue
        project = name.split("-")[0].replace("_", "-").lower()
        slow = []
        for position, index in enumerate(indexes.copy()):
            page = index + project + "/"
            try:
                links = Links(name)
                with urlopen(page, timeout=10) as response:
                    links.feed(response.read().decode("utf8"))
                if not links.href:
                    raise ValueError("wheel unavailable")
                url = urljoin(page, links.href)
                if urlsplit(url).scheme != "https":
                    raise ValueError("HTTPS required")
                fetch(url, dest, sha, try_faster=position + 1 < len(indexes))
                break
            except (OSError, ValueError) as exc:
                if isinstance(exc, SlowMirror):
                    slow.append(url)
                print(page, exc, flush=True)
                indexes.remove(index)
                indexes.append(index)
        else:
            # A slow but working source can be the only reachable one.
            for url in slow:
                try:
                    fetch(url, dest, sha)
                    break
                except (OSError, ValueError) as exc:
                    print(exc, flush=True)
            else:
                raise RuntimeError(f"无法下载 {name}，请重试或放入 {cache}")
        yield dest


def install(python, files, *args):
    subprocess.run([str(python), "-I", "-m", "pip", "install", "--no-index",
                    "--no-deps", "--no-compile", *args, *map(str, files)], check=True)


def inventory(folder):
    return {p.relative_to(folder).as_posix(): digest(p)
            for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts
            and p.name != ".installed.json"}


def healthy(folder):
    try:
        expected = json.loads((folder / ".installed.json").read_text())
        return bool(expected) and expected == inventory(folder)
    except (OSError, ValueError):
        return False


def extras():
    manifest = ROOT / "extras.json"
    target = ROOT / ("extras-" + digest(manifest)[:12])
    if not healthy(target):
        files = list(wheels(json.loads(manifest.read_text()), ROOT / "packages"))
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            staging = Path(tmp) / "lib"
            install(sys.executable, files, "--target", str(staging))
            records = inventory(staging)
            if not records:
                raise RuntimeError("扩展安装目录为空")
            (staging / ".installed.json").write_text(json.dumps(records))
            backup = Path(tmp) / "previous"
            if target.exists():
                target.rename(backup)
            try:
                staging.rename(target)
            except BaseException:
                if backup.exists():
                    backup.rename(target)
                raise
    pth = ROOT / ".python/Lib/site-packages/next-extras.pth"
    tmp = pth.with_suffix(".tmp")
    tmp.write_text(os.path.relpath(target, pth.parent), encoding="ascii")
    tmp.replace(pth)
    (ROOT / ".extras-enabled").touch()


if __name__ == "__main__":
    extras()
