"""Build a v7 non-Git migration kit without changing the legacy updater."""
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

SOURCE = Path(__file__).resolve().parents[1] / "scripts/portable/desktop_migration.py"
START = r"""@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
if not exist "%~dp0..\python_embeded\python.exe" (
    echo 请将 NextTrainer-Rescue 文件夹放到旧整合包根目录，然后再双击 Upgrade.bat。
    pause
    exit /b 2
)
"%~dp0..\python_embeded\python.exe" -I -X utf8 "%~dp0desktop_migration.py" rescue
set "rc=%errorlevel%"
if %rc% GEQ 2 pause
exit /b %rc%
"""


def build(output):
    with ZipFile(output, "x", ZIP_DEFLATED) as archive:
        archive.writestr("NextTrainer-Rescue/Upgrade.bat", START.replace("\n", "\r\n"))
        archive.writestr("NextTrainer-Rescue/desktop_migration.py", SOURCE.read_bytes())


if __name__ == "__main__":
    build(Path(sys.argv[1]))
