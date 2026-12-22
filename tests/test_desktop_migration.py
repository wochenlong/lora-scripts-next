"""Exercise the legacy desktop handoff without network access or user data."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.portable import desktop_migration as migration


class MigrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "旧版 QA"
        self.desktop = self.root / migration.FOLDER
        self.trainer = self.root / "Next-Trainer"
        self.script = self.trainer / "scripts/portable/launch_portable.bat"
        self.script.parent.mkdir(parents=True)
        self.script.write_bytes(b"@echo off\r\necho legacy\r\n")
        (self.trainer / "gui.py").touch()
        (self.root / migration.EXE).write_bytes(b"old console launcher")

    def tearDown(self):
        self.assertEqual((self.root / migration.EXE).read_bytes(), b"old console launcher")

    def test_old_digest_is_never_accepted_for_new_download(self):
        import hashlib
        exe = self.root / migration.EXE
        previous = hashlib.sha256(exe.read_bytes()).hexdigest()
        with patch.object(migration, "PREVIOUS_SHA256", {previous}):
            self.assertTrue(migration.verified(exe, installed=True))
            self.assertFalse(migration.verified(exe))
            bad = self.root / "unknown.exe"
            bad.write_bytes(b"unknown")
            self.assertFalse(migration.verified(bad, installed=True))

    def test_legacy_root_and_ambiguous_sources(self):
        source = self.root / "train"
        source.mkdir()
        self.assertEqual(dict(migration.sources(self.root))["train"], source)
        (self.trainer / "train").mkdir()
        with self.assertRaises(ValueError):
            list(migration.sources(self.root))

    def test_hub_cache_excludes_credentials(self):
        hub = self.root / "huggingface/hub"
        hub.mkdir(parents=True)
        (hub.parent / "token").write_bytes(b"fake")
        self.assertEqual(dict(migration.sources(self.root)), {"huggingface/hub": hub})

    def test_rescue_dispatcher_survives_removing_kit(self):
        self.desktop.mkdir()
        migration.enable(self.desktop)
        helper = self.script.with_name("desktop_migration.py")
        self.assertEqual(helper.read_bytes(), Path(migration.__file__).read_bytes())
        self.assertTrue((self.desktop / ".enabled").exists())

    def test_legacy_handoff_requires_confirmation(self):
        with patch.object(migration, "ask", return_value=False), patch.object(migration, "prepare") as install:
            self.assertEqual(migration.main(self.root, "legacy-offer"), 1)
            install.assert_not_called()
        with patch.object(migration, "ask", return_value=True), patch.object(migration, "prepare", return_value=self.desktop), patch.object(migration, "trial") as trial:
            self.assertEqual(migration.main(self.root, "legacy-offer"), 0)
            trial.assert_called_once_with(self.desktop, legacy=True)

    def test_decline(self):
        with patch.object(migration, "ask", return_value=False):
            self.assertEqual(migration.main(self.root, "offer"), 1)
        self.assertFalse(self.desktop.exists())

    def test_invalid_download_never_executes(self):
        with patch.object(migration, "download", lambda p: p.write_bytes(b"corrupt")), \
                patch.object(migration.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                migration.prepare(self.root)
            run.assert_not_called()
        self.assertFalse(self.desktop.exists())

    def test_offline(self):
        with patch.object(migration, "download", side_effect=OSError("offline")):
            with self.assertRaises(OSError):
                migration.prepare(self.root)
        self.assertFalse(self.desktop.exists())

    def test_existing_directory_preserved(self):
        self.desktop.mkdir()
        exe = self.desktop / migration.EXE
        exe.write_bytes(b"unrelated")
        with self.assertRaises(ValueError):
            migration.prepare(self.root)
        self.assertEqual(exe.read_bytes(), b"unrelated")

    def test_stale_log_cannot_enable(self):
        data = self.desktop / migration.DATA
        data.mkdir(parents=True)
        (data / "desktop.log").write_text(migration.READY)
        with patch.object(migration, "launch"), patch.object(migration.time, "sleep"):
            with self.assertRaises(TimeoutError):
                migration.trial(self.desktop)
        self.assertFalse((self.desktop / ".enabled").exists())

    def test_no_default_until_confirmed(self):
        data = self.desktop / migration.DATA
        data.mkdir(parents=True)
        with patch.object(migration, "launch", lambda _: (data / "desktop.log").write_text(migration.READY)), \
                patch.object(migration.time, "sleep"), patch.object(migration, "ask", return_value=False):
            migration.trial(self.desktop)
        self.assertFalse((self.desktop / ".enabled").exists())
        self.assertEqual(migration.main(self.root, "launch"), 1)

    def test_archive_hook_idempotent(self):
        self.desktop.mkdir()
        old = self.script.read_bytes()
        migration.enable(self.desktop)
        migration.enable(self.desktop)
        self.assertEqual(self.script.read_bytes().count(b"desktop_migration.py"), 1)
        self.assertTrue(self.script.read_bytes().endswith(old))
        self.assertEqual((self.desktop / "launch_portable.original").read_bytes(), old)

    def test_git_script_never_rewritten(self):
        self.desktop.mkdir()
        (self.trainer / ".git").mkdir()
        old = self.script.read_bytes()
        with self.assertRaises(RuntimeError):
            migration.enable(self.desktop)
        self.assertEqual(self.script.read_bytes(), old)

    @unittest.skipUnless(os.name == "nt", "NTFS")
    def test_shared_data_and_independent_presets(self):
        data = self.desktop / migration.DATA
        data.mkdir(parents=True)
        source = self.trainer / "datasets"
        source.mkdir()
        config = self.trainer / "config/autosave"
        config.mkdir(parents=True)
        (config / "run.toml").write_bytes(b"original")
        (config / "private.key").touch()
        migration.import_data(self.root, data)
        self.assertTrue((data / "datasets").samefile(source))
        (data / "config/autosave/run.toml").write_bytes(b"updated")
        self.assertEqual((config / "run.toml").read_bytes(), b"original")
        self.assertFalse((data / "config/autosave/private.key").exists())
        (data / "datasets").rmdir()
