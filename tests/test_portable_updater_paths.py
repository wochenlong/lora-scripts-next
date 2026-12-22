"""Regression: batch passes %~dp0 with trailing backslash to PowerShell."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMON_PS1 = REPO_ROOT / "scripts" / "portable" / "portable_updater_common.ps1"

requires_powershell = pytest.mark.skipif(
    shutil.which("powershell") is None,
    reason="PowerShell not available (Windows-only updater scripts)",
)


def _run_normalize(raw: str) -> str:
    cmd = (
        f". '{COMMON_PS1}'; "
        f"Normalize-PortableRootPath '{raw}'"
    )
    completed = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return completed.stdout.strip()


def test_portable_update_batch_templates_use_crlf() -> None:
    templates = REPO_ROOT / "build-scripts" / "templates"
    for name in ("Update-Next-Trainer-Release.bat", "Update-Next-Trainer.bat"):
        data = (templates / name).read_bytes()
        assert b"\r\n" in data, f"{name} must use CRLF for Windows cmd.exe"
        assert data.count(b"\n") == data.count(b"\r\n"), f"{name} must not use LF-only endings"


def test_portable_updater_ps1_files_have_utf8_bom() -> None:
    portable = REPO_ROOT / "scripts" / "portable"
    ps1_files = [
        "bootstrap_portable_updaters.ps1",
        "fix_portable_batch_crlf.ps1",
        "portable_updater_common.ps1",
        "show_portable_update_status.ps1",
        "update_from_release.ps1",
    ]
    for name in ps1_files:
        data = (portable / name).read_bytes()
        assert data.startswith(b"\xef\xbb\xbf"), f"{name} must start with UTF-8 BOM for PS 5.1"


def test_release_updater_uses_github_token_when_available() -> None:
    script = (
        REPO_ROOT / "scripts" / "portable" / "update_from_release.ps1"
    ).read_text(encoding="utf-8-sig")

    assert "$env:GITHUB_TOKEN" in script
    assert "$env:GH_TOKEN" in script
    assert '$headers["Authorization"] = "Bearer $githubToken"' in script


@requires_powershell
def test_normalize_strips_trailing_backslash_and_stray_quote() -> None:
    root = r"D:\pkg\SD-Trainer-v2.8.3"
    assert _run_normalize(root + "\\") == root
    assert _run_normalize(root + '\\"') == root


@requires_powershell
@pytest.mark.parametrize("caller,git,expect_bridge", [
    ("--no-bootstrap", False, True),
    ("Update-Next-Trainer.bat", False, False),
    ("--no-bootstrap", True, False),
])
def test_v7_handoff_is_limited_to_stale_tools_relaunch(tmp_path, caller, git, expect_bridge):
    root = tmp_path / "旧整合包 QA"
    trainer = root / "Next-Trainer"
    scripts = trainer / "scripts/portable"
    scripts.mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "tools/Update-Next-Trainer.bat").write_bytes(b"@echo off\r\n")
    if git:
        (trainer / ".git").mkdir()
    status = scripts / "show_portable_update_status.ps1"
    shutil.copyfile(COMMON_PS1.with_name(status.name), status)
    # Isolate network, and leave Python absent to exercise safe failure.
    (scripts / COMMON_PS1.name).write_text(
        "function Initialize-PortableUpdaterConsole {}\n"
        "function Normalize-PortableRootPath($p) { return $p }\n"
        "function Write-PortableUpdateStatusBanner {}\n", encoding="utf-8-sig")
    (scripts / "bootstrap_portable_updaters.ps1").write_text(
        "param($PortableRoot,[switch]$LegacyHandoff)\n"
        "if ($LegacyHandoff) { [IO.File]::WriteAllText((Join-Path $PortableRoot 'visited'),'yes') }\n"
        "exit 10\n", encoding="utf-8-sig")
    result = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(status),
         "-PortableRoot", str(root), "-UpdaterLabel", "Git", "-UpdaterFile", str(root / caller)],
        env={**os.environ, "PROJECT_DIR": str(trainer)}, capture_output=True, timeout=30)
    assert (root / "visited").exists() == expect_bridge
    assert result.returncode == (2 if expect_bridge else 0), result.stderr


@requires_powershell
def test_update_from_release_dry_run_accepts_batch_style_path(tmp_path: Path) -> None:
    portable_root = tmp_path / "PortableRoot"
    trainer = portable_root / "Next-Trainer"
    trainer.mkdir(parents=True)
    (trainer / "gui.py").write_text("# stub\n", encoding="utf-8")

    ps1 = REPO_ROOT / "scripts" / "portable" / "update_from_release.ps1"
    batch_style = str(portable_root) + "\\\""
    completed = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ps1),
            "-PortableRoot",
            batch_style,
            "-DryRun",
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert "DryRun: release metadata reachable." in completed.stdout
