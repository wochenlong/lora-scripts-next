"""Pin a trusted, final Windows release after packaging. No network or publication."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile


def pin(folder, helper):
    tag = folder.name
    if not re.fullmatch(r"v[0-9]+[.][0-9]+[.][0-9]+", tag):
        raise ValueError("Use a stable release folder, e.g. v3.5.0")
    exe = folder / "NextTrainer.exe"
    core = folder / "NextTrainer-core.zip"
    digest = hashlib.sha256(core.read_bytes()).hexdigest().upper()
    original = exe.read_bytes()
    sha = hashlib.sha256(original).hexdigest()
    # Only run the locally built executable in a fresh directory.
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / exe.name
        path.write_bytes(original)
        subprocess.run([str(path.resolve()), "--extract-only"], cwd=tmp, check=True, timeout=300)
        state = (Path(tmp) / "NextTrainerData/.versions/state").read_text(encoding="utf-8-sig")
        if state.splitlines()[0] != f"{tag} {digest}":
            raise ValueError("Embedded tag or core digest differs from the selected release")
    source = helper.read_text(encoding="utf-8")
    old = re.search(r'^SHA256 = "([a-f0-9]{64})"$', source, re.M).group(1)
    if old != sha and old not in source.split("PREVIOUS_SHA256 = ", 1)[1].splitlines()[0]:
        raise ValueError("Review and preserve the previous launcher digest before switching")
    previous = re.search(r'^TAG = "v([0-9.]+)"$', source, re.M).group(1)
    if tuple(map(int, tag[1:].split("."))) <= tuple(map(int, previous.split("."))):
        if tag == "v" + previous and old == sha:
            return
        raise ValueError("Do not downgrade or replace a published launcher under the same tag")
    source, count = re.subn(r'^TAG = "v[0-9.]+"$', f'TAG = "{tag}"', source, flags=re.M)
    if count != 1:
        raise ValueError("Invalid launcher tag declaration")
    source = source.replace(f'SHA256 = "{old}"', f'SHA256 = "{sha}"')
    compile(source, str(helper), "exec")
    helper.write_text(source, encoding="utf-8")
    print(tag, sha, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trusted_local_release", type=Path)
    pin(parser.parse_args().trusted_local_release,
        Path(__file__).resolve().parents[1] / "scripts/portable/desktop_migration.py")
