"""Desktop backend-only engine snapshots. Keep metadata required by pip."""
import hashlib
from pathlib import Path
import sys
import zipfile

MEDIA = {".png", ".jpeg", ".jpg", ".gif", ".webp", ".svg", ".mp4", ".mkv", ".mov",
         ".avi", ".webm", ".m4v", ".ipynb", ".avif", ".bmp", ".ico", ".wav", ".mp3"}
SKIP = {"docs", "doc", "images", "examples", "example", "demo", "demos", "bench", "tests",
        "test", ".github", ".ai", "colab", "benchmarks", "videos", "screenshots"}


def runtime_file(name, engine):
    path = Path(name)
    if path.suffix.lower() in MEDIA or SKIP.intersection(part.lower() for part in path.parts[:-1]):
        return False
    if path.name.lower().startswith(("license", "notice", "copying", "copyright")):
        return True
    if engine in ("musubi", "kohaku") and name in ("README.md", "pyproject.toml", "setup.py", "MANIFEST.in"):
        return True
    if path.suffix.lower() in (".md", ".rst") or path.name in (".gitignore", "pytest.ini", "_typos.toml"):
        return False
    if engine == "musubi":
        return name.startswith("src/") or name.endswith(".py")
    if engine == "kohaku":
        return name.startswith(("src/", "configs/", "scripts/train/", "scripts/sample/",
                                "scripts/export/", "scripts/data/", "scripts/doctor/", "scripts/probe/"))
    return True


def trim_kohaku(source, dest):
    with zipfile.ZipFile(source) as upstream, zipfile.ZipFile(dest, "w") as output:
        output.comment = upstream.comment
        for entry in upstream.infolist():
            if not entry.is_dir() and runtime_file(entry.filename, "kohaku"):
                output.writestr(entry, upstream.read(entry), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    print(hashlib.sha256(Path(dest).read_bytes()).hexdigest())


if __name__ == "__main__":
    trim_kohaku(sys.argv[1], sys.argv[2])
