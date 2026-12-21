"""Build an offline or HTTPS version catalog from trusted release directories."""
import hashlib
import json
from pathlib import Path
import re
import sys


def build(root):
    releases = []
    for folder in sorted(root.iterdir()):
        if not re.fullmatch(r"v?[0-9]+[.][0-9]+[.][0-9]+", folder.name):
            continue
        core = folder / "NextTrainer-core.zip"
        if not core.is_file():
            continue
        assets = []
        for path in [core, *sorted(folder.glob("NextTrainer-from-*.gz"))]:
            size = path.stat().st_size
            if not 0 < size <= 100_000_000:
                raise ValueError(path)
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            assets.append(dict(name=path.name, size=size, digest="sha256:" + sha))
        releases.append(dict(tag_name=folder.name, assets=assets))
    if not releases:
        raise ValueError("No release folders containing NextTrainer-core.zip")
    (root / "releases.json").write_text(json.dumps(releases, indent=2), encoding="utf-8")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
