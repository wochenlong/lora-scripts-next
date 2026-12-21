"""Build the offline x64 core from the tracked application and verified wheels."""
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path

from packages import ROOT, digest, fetch, install, wheels

REPO = ROOT.parents[1]
CACHE = ROOT / "cache"
OUT = ROOT / "out"
PYTHON = "https://api.nuget.org/v3-flatcontainer/python/3.10.11/python.3.10.11.nupkg"
PY_HASH = "7c6f99b160a36a7e09492dfcff2b0a3a60bb5229ca44cdcc3ecb32871a6144d0"


def prepare():
    lock = ROOT / "core.json"
    runtime = CACHE / ("runtime-" + digest(lock)[:12])
    if not runtime.exists():
        fetch(PYTHON, CACHE / "python.zip", PY_HASH)
        files = list(wheels(json.loads(lock.read_text()), CACHE / "wheels"))
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            with zipfile.ZipFile(CACHE / "python.zip") as archive:
                archive.extractall(tmp)
            tools = Path(tmp) / "tools"
            install(tools / "python.exe", files)
            subprocess.run([tools / "python.exe", "-I", "-m", "pip", "check"], check=True)
            tools.rename(runtime)
    return runtime


def build():
    OUT.mkdir(exist_ok=True)
    runtime = prepare()
    tracked = subprocess.check_output([
        "git", "ls-files", "-z", "gui.py", "apply_lora_next_anima_defaults.py",
        "mikazuki", "config", "scripts", "vendor", "frontend/dist",
        "LICENSE", "NOTICE.md", "CONTRIBUTORS.md", "train_monitor"
    ], cwd=REPO).decode().strip("\0").split("\0")
    with zipfile.ZipFile(OUT / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name in tracked:
            z.write(REPO / name, name)
        for path in runtime.rglob("*"):
            rel = path.relative_to(runtime)
            if not path.is_file() or "__pycache__" in rel.parts or path.suffix == ".pyc":
                continue
            if rel.parts[0] == "Scripts" and path.name != "uv.exe":
                continue  # pip's generated shims hardcode the build machine path
            z.write(path, Path(".python") / rel)
        for name in ("Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.Wpf.dll",
                     "WebView2Loader.dll", "NextTrainerPreview.exe"):
            z.write(ROOT.parent / name, name)
        for name in ("packages.py", "extras.json", "core.json"):
            z.write(ROOT / name, name)
        reqs = (REPO / "requirements.txt").read_text(encoding="utf-8-sig").splitlines()
        optional = ("opencv-python", "onnxruntime-gpu", "tensorboard", "modelscope")
        z.writestr("requirements.txt", "\n".join(x for x in reqs if not x.startswith(optional)))
    print("Archive bytes:", (OUT / "app.zip").stat().st_size)


if __name__ == "__main__":
    build()
