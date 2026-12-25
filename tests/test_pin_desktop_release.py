import hashlib
from pathlib import Path
import runpy
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
pin = runpy.run_path(str(ROOT / "build-scripts/pin_desktop_release.py"))["pin"]


def test_pin_only_matching_stable_release(tmp_path):
    helper = tmp_path / "desktop_migration.py"
    original = (ROOT / "scripts/portable/desktop_migration.py").read_bytes()
    helper.write_bytes(original)
    tag = "v99.0.0"
    release = tmp_path / tag
    release.mkdir()
    exe = release / "NextTrainer.exe"
    exe.write_bytes(b"test")
    core = release / "NextTrainer-core.zip"
    core.write_bytes(b"core")

    def extract(args, cwd, **kwargs):
        state = Path(cwd) / "NextTrainerData/.versions/state"
        state.parent.mkdir(parents=True)
        state.write_text(tag + " " + hashlib.sha256(b"core").hexdigest().upper())

    with patch("subprocess.run", side_effect=extract):
        with pytest.raises(ValueError):
            pin(tmp_path / "v3.5.0-dev", helper)
        core.write_bytes(b"wrong")
        with pytest.raises(ValueError):
            pin(release, helper)
        assert helper.read_bytes() == original
        core.write_bytes(b"core")
        # Simulate review of the currently pinned digest before a future release.
        source = helper.read_text(encoding="utf-8")
        current = source.split('\nSHA256 = "', 1)[1].split('"', 1)[0]
        marker = "PREVIOUS_SHA256 = frozenset({"
        helper.write_text(source.replace(marker, marker + f'"{current}", '), encoding="utf-8")
        pin(release, helper)
        pin(release, helper)
        assert hashlib.sha256(b"test").hexdigest() in helper.read_text(encoding="utf-8")
        exe.write_bytes(b"different")
        with pytest.raises(ValueError):
            pin(release, helper)
