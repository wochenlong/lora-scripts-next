"""Run with the previous NextTrainer.exe as argument after packaging Windows."""
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def exercise(previous):
    out = Path(__file__).resolve().parent / "out"
    with tempfile.TemporaryDirectory(prefix="NT 自更新 ") as root:
        exe = Path(root) / "NextTrainer.exe"
        stage = Path(root) / "NextTrainer-update-test.exe"
        shutil.copyfile(previous, exe)
        shutil.copyfile(out / "NextTrainer.exe", stage)
        home = exe.parent / "NextTrainerData"
        state = home / ".versions" / "state"
        marker = home / ".core-version"

        def run(*args, success=True):
            p = subprocess.run([*args, "--extract-only"], capture_output=True, timeout=180)
            print(p.returncode, p.stderr.decode("mbcs", errors="replace"), flush=True)
            assert (p.returncode == 0) == success

        run(exe)
        saved = state.read_bytes()
        original = marker.read_text()
        new = digest(out / "app.zip")
        assert original != new
        tag = (out / "Payload.cs").read_text().split('"')[1]
        args = [stage, "--wait", "2147483647", "--apply-launcher", tag, new, original, original]
        user = home / "my training.toml"
        user.write_text("keep")
        run(*args, "0" * 64, success=False)
        with exe.open("rb"):
            run(*args, digest(stage), success=False)
        assert state.read_bytes() == saved and marker.read_text() == original
        assert digest(exe) == digest(previous)
        run(*args, digest(stage))
        assert digest(exe) == digest(stage) and marker.read_text() == new
        assert digest(Path(str(exe) + ".bak")) == digest(previous)
        run(exe)
        run(exe, "--rollback")
        assert state.read_text().splitlines()[0].endswith(original)
        assert user.read_text() == "keep"


if __name__ == "__main__":
    exercise(Path(sys.argv[1]))
