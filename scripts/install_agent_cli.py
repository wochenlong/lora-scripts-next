"""Install a per-user Windows command for an already configured source checkout."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, default=Path(os.environ.get("LOCALAPPDATA", Path.home()))
                        / "NextTrainer" / "bin")
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Use python -m mikazuki.agent_cli on other platforms.")
    dest = args.bin_dir.resolve() / "next-trainer.cmd"
    exe = Path(sys.executable)
    if any(c in str(exe) + str(ROOT) for c in "%!\n\r"):
        parser.error("Unsupported command interpreter path.")
    launcher = ('@echo off\r\nsetlocal\r\n'
                f'set "NEXT_TRAINER_PYTHON={exe}"\r\n'
                f'"{ROOT / "next-trainer.cmd"}" %*\r\n')
    try:
        payload = launcher.encode("mbcs")
        if payload.decode("mbcs") != launcher:
            parser.error("This path is not representable in the Windows code page.")
        if dest.is_symlink() or (dest.exists() and dest.read_bytes() != payload):
            parser.error("Refusing to replace a different launcher. Choose --bin-dir.")
        if args.uninstall:
            dest.unlink(missing_ok=True)
        else:
            subprocess.run([str(exe), "-m", "mikazuki.agent_cli", "--version"], cwd=ROOT,
                           capture_output=True, check=True)
            dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not dest.exists():
                with dest.open("xb") as stream:
                    stream.write(payload)
    except (OSError, subprocess.CalledProcessError):
        parser.error("Check the installation, interpreter and destination permissions.")
    print(json.dumps({"command": str(dest), "installed": not args.uninstall, "path_modified": False}))


if __name__ == "__main__":
    main()
