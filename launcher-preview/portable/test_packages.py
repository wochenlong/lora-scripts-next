import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

import packages


class Response(io.BytesIO):
    def __init__(self, payload, status=200, **headers):
        super().__init__(payload)
        self.status = status
        self.headers = headers


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name) / "demo-1-py3-none-any.whl"
        self.sha = hashlib.sha256(b"abcdef").hexdigest()
        self.url = "https://example.org/demo"
        self.part = self.dest.with_name(self.dest.name + ".part")

    def test_resume_and_offline_cache(self):
        self.part.write_bytes(b"abc")
        with patch("packages.urlopen", return_value=Response(
            b"def", 206, **{"Content-Range": "bytes 3-5/6"}
        )) as get:
            packages.fetch(self.url, self.dest, self.sha)
            self.assertEqual(get.call_args.args[0].get_header("Range"), "bytes=3-")
            self.assertEqual(list(packages.wheels({self.dest.name: self.sha}, self.dest.parent)), [self.dest])
            get.assert_called_once()

    def test_server_ignores_range(self):
        self.part.write_bytes(b"abc")
        with patch("packages.urlopen", return_value=Response(b"abcdef")):
            packages.fetch(self.url, self.dest, self.sha)
        self.assertEqual(self.dest.read_bytes(), b"abcdef")

    def test_bad_hash_does_not_replace(self):
        self.dest.write_bytes(b"old")
        with patch("packages.urlopen", return_value=Response(b"wrong")):
            with self.assertRaises(ValueError):
                packages.fetch(self.url, self.dest, self.sha)
        self.assertEqual(self.dest.read_bytes(), b"old")
        self.assertFalse(self.part.exists())

    def test_mirror_on_error(self):
        page = f'<a href="/packages/{self.dest.name}">wheel</a>'
        with patch("packages.urlopen", side_effect=[URLError("offline"), Response(page.encode()), Response(b"abcdef")]) as get:
            list(packages.wheels({self.dest.name: self.sha}, self.dest.parent))
        self.assertTrue(get.call_args_list[1].args[0].startswith(packages.INDEXES[1]))
        self.assertEqual(self.dest.read_bytes(), b"abcdef")

    def test_extension_repair(self):
        root = self.dest.parent
        (root / "extras.json").write_text("{}")
        (root / ".python/Lib/site-packages").mkdir(parents=True)

        def install(_, files, flag, target):
            folder = Path(target)
            folder.mkdir()
            (folder / "module.py").write_bytes(b"good")

        with patch.object(packages, "ROOT", root), patch.object(packages, "install", side_effect=install) as pip:
            packages.extras()
            module = next(root.glob("extras-*/module.py"))
            packages.extras()
            self.assertEqual(pip.call_count, 1)
            module.unlink()
            packages.extras()
            self.assertEqual(module.read_bytes(), b"good")
            module.write_bytes(b"oops")
            packages.extras()
            self.assertEqual(module.read_bytes(), b"good")
            self.assertEqual(pip.call_count, 3)
