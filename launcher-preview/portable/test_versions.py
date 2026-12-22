"""End-to-end tests for the packaged Windows bootstrap (no network or training)."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile


@unittest.skipUnless(os.name == "nt", "Windows packaging test")
class UpdateTests(unittest.TestCase):
    def test_switch(self):
        out = Path(__file__).resolve().parent / "out"
        with tempfile.TemporaryDirectory(prefix="nt-") as work:
            exe = Path(work) / "NextTrainer.exe"
            shutil.copyfile(out / exe.name, exe)
            home = exe.parent / "NextTrainerData"
            versions = home / ".versions"
            state = versions / "state"

            def start(*args, success=True):
                result = subprocess.run([exe, "--extract-only", *args], capture_output=True, timeout=150)
                self.assertEqual(result.returncode == 0, success, result.stderr)

            def lines():
                return state.read_text().splitlines()

            def stage(active, previous="", pending="", applying=""):
                state.write_text("\n".join([active, previous, pending, applying]) + "\n")

            start()
            base = lines()[0]
            config = home / "config/default.toml"
            config.write_text("# user edits")
            model = home / "models" / "example"
            model.parent.mkdir(exist_ok=True)
            model.write_text("keep")
            sample = home / "frontend/dist/index.html"
            original = sample.read_bytes()
            test = versions / "candidate.zip"
            # Copy zip entries without recompressing hundreds of MB for the fixture.
            shutil.copyfile(out / "app.zip", test)
            with zipfile.ZipFile(test, "a") as z:
                z.writestr("frontend/dist/assets/new.js", "new")
                z.writestr("frontend/dist/assets/edited.js", "stock")
            sha = hashlib.sha256(test.read_bytes()).hexdigest().upper()
            test.rename(versions / (sha + ".zip"))
            candidate = "v99.0.0 " + sha
            added = home / "frontend/dist/assets/new.js"

            stage(base, pending="v98.0.0 " + "A" * 64)
            (versions / ("A" * 64 + ".zip")).write_bytes(b"bad hash")
            start(success=False)
            self.assertEqual(lines(), [base, "", "", ""])
            added.write_text("user file")
            stage(base, pending=candidate)
            start(success=False)
            self.assertEqual(added.read_text(), "user file")
            self.assertEqual(lines()[0], base)
            added.unlink()
            stage(base, pending=candidate)
            start()
            self.assertEqual(lines()[:2], [candidate, base])
            self.assertEqual(added.read_text(), "new")
            start("--rollback")
            self.assertEqual(lines()[:2], [base, candidate])
            self.assertFalse(added.exists())
            # Interrupted write before the commit point.
            sample.write_bytes(b"broken")
            added.write_text("new")
            stage(base, applying=candidate)
            start()
            self.assertEqual(sample.read_bytes(), original)
            self.assertFalse(added.exists())
            self.assertEqual(lines(), [base, "", "", ""])
            self.assertEqual(config.read_text(), "# user edits")
            self.assertEqual(model.read_text(), "keep")

            archive = versions / (sha + ".zip")
            backup = versions / "verified-copy"
            shutil.copyfile(archive, backup)
            for action in ("--rollback", "--repair"):
                stage(base, pending=candidate)
                start()
                self.assertEqual(lines()[0], candidate)
                self.assertEqual(added.read_text(), "new")
                recovery = versions / (sha + ".recovery")
                self.assertTrue(recovery.exists())
                edited = added.with_name("edited.js")
                edited.write_text("local")
                unrelated = added.with_name("user.js")
                unrelated.write_text("personal")
                if action == "--repair":
                    archive.write_bytes(b"corrupt")
                else:
                    archive.unlink(missing_ok=True)
                sample.write_bytes(b"damaged")
                start(action)
                self.assertEqual(lines(), [base, "", "", ""])
                self.assertFalse(added.exists(), "obsolete asset survived recovery")
                self.assertFalse(recovery.exists())
                self.assertEqual(edited.read_text(), "local")
                self.assertEqual(unrelated.read_text(), "personal")
                edited.unlink()
                self.assertEqual(sample.read_bytes(), original)
                self.assertEqual(config.read_text(), "# user edits")
                self.assertEqual(model.read_text(), "keep")
                shutil.copyfile(backup, archive)
            stage(base, pending=candidate)
            start()
            self.assertEqual(lines()[0], candidate)


if __name__ == "__main__":
    unittest.main()
