"""Check release artifacts without fetching dependencies or running training."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from engine_files import MEDIA, SKIP
from release_index import build


class DistributionTests(unittest.TestCase):
    def test_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            version = root / "v3.4.0"
            version.mkdir()
            (version / "NextTrainer-core.zip").write_bytes(b"payload")
            build(root)
            release, = json.loads((root / "releases.json").read_text())
            self.assertEqual(release["tag_name"], version.name)
            asset, = release["assets"]
            self.assertEqual(asset["digest"], "sha256:" + hashlib.sha256(b"payload").hexdigest())
            self.assertEqual(asset["size"], 7)

    def test_desktop_backends(self):
        out = Path(__file__).parent / "out"
        with zipfile.ZipFile(out / "app.zip") as core:
            kohya = [p for p in core.namelist() if p.startswith("vendor/sd-scripts/")]
            self.assertFalse(any("/bitsandbytes_windows/" in name for name in kohya))
            self.assertEqual(core.read("mikazuki/VERSION").strip(), (Path(__file__).resolve().parents[2] / "VERSION").read_bytes().strip())
            packages = ".python/Lib/site-packages/"
            self.assertIn(packages + "numpy/testing/__init__.py", core.namelist())
            for package in ("numpy", "pandas"):
                self.assertFalse(any(name.startswith(packages + package + "/tests/") for name in core.namelist()))
            self.assertIn("vendor/sd-scripts/train_network.py", kohya)
            self.assertIn("vendor/sd-scripts/LICENSE.md", kohya)
            with zipfile.ZipFile(io.BytesIO(core.read("vendor/kohaku-moss/source.zip"))) as moss:
                self.assertIn("scripts/train/moss.py", moss.namelist())
                self.assertIn("LICENSE", moss.namelist())
                files = kohya + moss.namelist()
            with zipfile.ZipFile(io.BytesIO(core.read("vendor/vendor-bundle.zip"))) as musubi:
                self.assertIn("musubi-tuner/pyproject.toml", musubi.namelist())
                self.assertEqual(len(musubi.read("musubi-tuner/.source_commit")), 40)
                files.extend(musubi.namelist())
            for name in files:
                p = Path(name)
                self.assertNotIn(p.suffix.lower(), MEDIA, name)
                self.assertFalse(SKIP.intersection(p.parts[:-1]), name)
