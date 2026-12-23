"""Build the offline x64 core from the tracked application and verified wheels."""
import json
import subprocess
import tempfile
import zipfile
from pathlib import Path

from engine_files import runtime_file
from packages import ROOT, digest, fetch, install, wheels

REPO = ROOT.parents[1]
CACHE = ROOT / "cache"
OUT = ROOT / "out"
PYTHON = "https://api.nuget.org/v3-flatcontainer/python/3.10.11/python.3.10.11.nupkg"
PY_HASH = "7c6f99b160a36a7e09492dfcff2b0a3a60bb5229ca44cdcc3ecb32871a6144d0"


def musubi_bundle():
    # Preserve package metadata and upstream license notes.
    pin = "e0cbd8f3dfe38365b10f8bc790b980f8894e8ba1"
    src = CACHE / "musubi.zip"
    fetch(f"https://codeload.github.com/kohya-ss/musubi-tuner/zip/{pin}", src,
          "57297b38c87d1b4e859a387fdff10b2e9179fb3b18b139144908c72f26fd9b60")
    path = OUT / "vendor-bundle.zip"
    with zipfile.ZipFile(src) as upstream, zipfile.ZipFile(path, "w") as bundle:
        if upstream.comment.decode("ascii") != pin:
            raise ValueError("Musubi snapshot revision mismatch")
        for item in upstream.infolist():
            if item.is_dir():
                continue
            name = item.filename.split("/", 1)[1]
            if not runtime_file(name, "musubi"):
                continue
            info = zipfile.ZipInfo("musubi-tuner/" + name, item.date_time)
            bundle.writestr(info, upstream.read(item), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        bundle.writestr(zipfile.ZipInfo("musubi-tuner/.source_commit"), pin)
    return path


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


def include_runtime(rel):
    # Preserve the stdlib, ensurepip, and public helpers such as numpy.testing.
    return not (rel.parts[:2] == ("Lib", "site-packages") and "tests" in rel.parts[3:-1])


def build():
    OUT.mkdir(exist_ok=True)
    runtime = prepare()
    tracked = subprocess.check_output([
        "git", "ls-files", "-z", "gui.py", "apply_lora_next_anima_defaults.py",
        "mikazuki", "config", "scripts", "vendor", "frontend/dist",
        "LICENSE", "NOTICE.md", "CONTRIBUTORS.md", "train_monitor"
    ], cwd=REPO).decode().strip("\0").split("\0")
    if "mikazuki/engines/disk_space.py" not in tracked:
        raise RuntimeError("Stage mikazuki/engines/disk_space.py before packaging the desktop runtime.")
    # Vite writes content-hashed chunks under an ignored directory. A fresh
    # index.html with unstaged chunks would otherwise ship a broken workspace.
    dist = REPO / "frontend/dist"
    expected = {name for name in tracked if name.startswith("frontend/dist/")}
    actual = {path.relative_to(REPO).as_posix() for path in dist.rglob("*") if path.is_file()}
    if "frontend/dist/index.html" not in actual or actual != expected:
        raise RuntimeError("Frontend assets differ from the Git index. Run npm run check, review frontend/dist "
                           "and stage the generated files with git add -f frontend/dist before packaging.")
    with zipfile.ZipFile(OUT / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
        # The 3.4 bootstrap rejects new top-level paths on core upgrades.
        z.write(REPO / "VERSION", "mikazuki/VERSION")
        z.write(musubi_bundle(), "vendor/vendor-bundle.zip")
        for name in tracked:
            # Manual CUDA 11.x overrides. The installer resolves bitsandbytes itself.
            if name.startswith("vendor/sd-scripts/bitsandbytes_windows/"):
                continue
            if name.startswith("vendor/sd-scripts/") and not runtime_file(name[len("vendor/sd-scripts/"):], "kohya"):
                continue
            if name == "vendor/kohaku-moss/README.md":
                continue
            z.write(REPO / name, name)
        for path in runtime.rglob("*"):
            rel = path.relative_to(runtime)
            if not path.is_file() or "__pycache__" in rel.parts or path.suffix == ".pyc":
                continue
            if not include_runtime(rel):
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
