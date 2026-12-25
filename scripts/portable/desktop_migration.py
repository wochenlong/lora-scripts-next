"""Opt-in Windows desktop handoff. Never replace the legacy executable."""
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

TAG = "v3.5.1"
URL = f"https://github.com/wochenlong/lora-scripts-next/releases/download/{TAG}/NextTrainer.exe"
SHA256 = "5649267428cbcd8def173485d7d3386e732cbff7127a751c920639ce96fa4174"
PREVIOUS_SHA256 = frozenset({"68cf5b5a47e2842d733f409105a938dabaa7ee9d6c45ad2f708af71a397ffa64", "dcbb49fa6b85e6bacd1b9d1cea21d9a1f5c23d239f21e7a80c4c0ecd42e13548"})
FOLDER = "NextTrainer-Desktop"
EXE = "NextTrainer.exe"
DATA = "NextTrainerData"
SHARED = ("sd-models", "datasets", "train", "output", "huggingface/hub", "tagger-models")
PRESETS = ("config/autosave", "config/presets", "toml/autosave")
READY = "Workspace loaded http://127.0.0.1:28081/"


def verified(path, *, installed=False):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    value = digest.hexdigest()
    return value == SHA256 or (installed and value in PREVIOUS_SHA256)


def ask(text):
    # Default to No, including when a dialog cannot be displayed.
    return ctypes.windll.user32.MessageBoxW(None, text, "Next Trainer", 0x10124) == 6


def download(target):
    with urllib.request.urlopen(URL, timeout=45) as response, target.open("xb") as out:
        total = 0
        for chunk in iter(lambda: response.read(1024 * 1024), b""):
            total += len(chunk)
            if total > 100_000_000:
                raise ValueError("下载超过预期大小")
            out.write(chunk)


def safe_source(root, relative):
    path = root / relative
    if path.resolve() != path:
        raise ValueError(f"请手动确认联接或符号链接路径：{path}")
    return path


def sources(root):
    trainer = root / "Next-Trainer"
    for name in SHARED:
        # Legacy archives keep data at the root. Newer packages reverse the
        # direction of the junction. Never follow a link outside these two paths.
        choices = [trainer / name, root / name]
        if name in ("huggingface/hub", "tagger-models"):
            choices.reverse()
        paths = [p for p in choices if p.is_dir()]
        if not paths:
            continue
        resolved = paths[0].resolve()
        if resolved not in choices:
            raise ValueError(f"请手动确认外部数据目录：{paths[0]}")
        if any(not p.samefile(resolved) for p in paths):
            raise ValueError(f"存在两个独立的 {name} 目录，请先确认数据位置")
        yield name, resolved


def import_data(root, data):
    import _winapi
    for name, src in sources(root):
        dest = data / name
        if os.path.lexists(dest):
            raise FileExistsError(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        _winapi.CreateJunction(str(src), str(dest))
        if not dest.samefile(src):
            raise RuntimeError(f"目录连接失败：{name}")
    for folder in PRESETS:
        source = safe_source(root, Path("Next-Trainer") / folder)
        if not source.is_dir():
            continue
        for parent, dirs, names in os.walk(source):
            # Python 3.10 follows NTFS junctions even with followlinks=False.
            dirs[:] = [n for n in dirs if (Path(parent) / n).resolve() == Path(parent) / n]
            for name in names:
                path = Path(parent) / name
                if path.suffix.lower() not in {".toml", ".json"}:
                    continue
                dest = data / folder / path.relative_to(source)
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(safe_source(root, path.relative_to(root)), dest)


def prepare(root):
    desktop = safe_source(root, FOLDER)
    if desktop.exists():
        if not (desktop / ".prepared").is_file() or not verified(desktop / EXE, installed=True):
            raise ValueError(f"已有目录未通过校验，不会覆盖：{desktop}")
        return desktop
    # Keep junctions out of temporary cleanup. Windows rename fails on collisions.
    with tempfile.TemporaryDirectory(dir=root, prefix=".desktop-") as tmp:
        exe = Path(tmp) / EXE
        download(exe)
        if not verified(exe):
            raise ValueError("桌面启动器 SHA-256 校验失败")
        desktop.mkdir()
        exe.rename(desktop / EXE)
    try:
        subprocess.run([str(desktop / EXE), "--extract-only"], cwd=desktop,
                       timeout=300, check=True)
        data = desktop / DATA
        if not (data / "gui.py").is_file():
            raise ValueError("桌面核心解压不完整")
        import_data(root, data)
        (desktop / "Use-Legacy.bat").write_bytes(
            b'@echo off\r\nif exist "%~dp0.enabled" del "%~dp0.enabled"\r\n'
            b'if exist "%~dp0.enabled" exit /b 1\r\necho Legacy launch restored.\r\npause\r\n')
        (desktop / ".prepared").touch()
    except Exception:
        desktop.rename(root / (FOLDER + ".failed-" + str(time.time_ns())))
        raise
    return desktop


def launch(desktop):
    if not verified(desktop / EXE, installed=True):
        raise ValueError("桌面入口已变化，请重新校验")
    env = os.environ.copy()
    hub = desktop / DATA / "huggingface/hub"
    if hub.is_dir():
        env["HF_HUB_CACHE"] = str(hub)
    subprocess.Popen([str(desktop / EXE)], cwd=desktop, env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def enable(desktop):
    root = desktop.parent
    trainer = root / "Next-Trainer"
    script = safe_source(root, "Next-Trainer/scripts/portable/launch_portable.bat")
    original = script.read_bytes()
    if b"desktop_migration.py" not in original:
        if (trainer / ".git").exists():
            raise RuntimeError("请先执行整合包 Git 更新，再启用默认入口")
        # Older 7z builds do not receive a Git checkout. Preserve the entire
        # original batch body, including its encoding and command arguments.
        prefix = br'@if exist "%~dp0..\..\..\NextTrainer-Desktop\.enabled" (' + b"\r\n"
        prefix += br'    "%~dp0..\..\..\python_embeded\python.exe" -I "%~dp0desktop_migration.py" launch' + b"\r\n"
        prefix += b"    if not errorlevel 1 exit /b 0\r\n)\r\n"
        if not original.lower().startswith(b"@echo off"):
            raise ValueError("无法识别旧启动脚本，保留手动启动方式")
        backup = desktop / "launch_portable.original"
        if not backup.exists():
            backup.write_bytes(original)
        if backup.read_bytes() != original:
            raise ValueError("旧启动脚本已改变，不覆盖")
        with tempfile.NamedTemporaryFile(dir=script.parent, delete=False) as tmp:
            tmp.write(prefix + original)
        os.replace(tmp.name, script)
    # The rescue kit runs outside the package scripts. Keep its dispatcher
    # available after the kit is removed without replacing any existing code.
    helper = script.with_name("desktop_migration.py")
    if not helper.exists():
        if (trainer / ".git").exists():
            raise RuntimeError("请先更新 Git 整合包")
        with helper.open("xb") as output:
            output.write(Path(__file__).read_bytes())
    (desktop / ".enabled").touch()


def trial(desktop, *, legacy=False):
    log = desktop / DATA / "desktop.log"
    offset = log.stat().st_size if log.exists() else 0
    launch(desktop)
    print("请在桌面启动器点击播放。等待工作区加载，超时将保留原入口。", flush=True)
    for _ in range(180):
        time.sleep(1)
        if log.exists():
            with log.open("rb") as stream:
                stream.seek(offset)
                if READY.encode() in stream.read():
                    break
    else:
        raise TimeoutError("未确认工作区启动，保留原入口")
    note = ("旧脚本随后可能提示 Git 更新失败。该提示仅针对旧版代码，不影响桌面迁移。\n"
            if legacy else "")
    if ask(note + "请确认工作区和旧数据正常。以后默认进入桌面版？\n"
           "关闭桌面后运行 NextTrainer-Desktop\\Use-Legacy.bat 可恢复旧入口。"):
        enable(desktop)


def main(root, action):
    desktop = safe_source(root, FOLDER)
    enabled = (desktop / ".enabled").is_file()
    if action == "launch":
        if not enabled:
            return 1
        launch(desktop)
        return 0
    if action not in ("offer", "legacy-offer") or not (root / "Next-Trainer/gui.py").is_file():
        return 1
    if enabled:
        print("Desktop already enabled. Open the launcher to manage desktop updates.")
        launch(desktop)
        return 0
    script = root / "Next-Trainer/scripts/portable/launch_portable.bat"
    if not script.is_file() or ((root / "Next-Trainer/.git").exists()
                                and b"desktop_migration.py" not in script.read_bytes()):
        print("请先完成旧版启动脚本更新，再迁移至桌面版。")
        return 1
    names = "、".join(name for name, _ in sources(root)) or "未检测到标准数据目录"
    if not ask(f"切换至官方桌面预览 {TAG}（未签名，约 86 MB）？\n"
               f"独立安装到 {desktop}\n共享读写：{names}。修改和删除也会影响旧数据。\n"
               "复制训练预设和自动保存文件，保留原配置。引擎环境需另装。\n"
               "请先停止训练并关闭旧工作区。选择否可继续旧版流程。"):
        return 1
    trial(prepare(root), legacy=action == "legacy-offer")
    return 0


if __name__ == "__main__":
    try:
        location = Path(__file__).resolve()
        if sys.argv[1] == "rescue":
            root = location.parents[1]
            if location.parent.name != "NextTrainer-Rescue" or not (root / "Next-Trainer/gui.py").is_file():
                raise RuntimeError("请将 NextTrainer-Rescue 文件夹放在旧整合包根目录")
            if (root / "Next-Trainer/.git").exists():
                raise RuntimeError("Git 整合包请使用原检查更新入口")
            helper = safe_source(root, "Next-Trainer/scripts/portable/desktop_migration.py")
            if helper.exists() and helper.read_bytes() != location.read_bytes():
                raise RuntimeError("已有其他版本迁移程序，保留原文件，请使用原更新入口")
            sys.exit(main(root, "offer"))
        sys.exit(main(location.parents[3], sys.argv[1]))
    except Exception as exc:
        print(f"Desktop migration failed / 桌面启动失败，保留旧入口：{exc}", file=sys.stderr)
        sys.exit(2)
