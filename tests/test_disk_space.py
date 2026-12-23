from types import SimpleNamespace

import pytest

from mikazuki.engines import disk_space


def test_install_space_before_directory_creation(tmp_path, monkeypatch):
    seen = []

    def usage(path):
        seen.append(path)
        return SimpleNamespace(free=1024 * disk_space.MIB)

    monkeypatch.setattr(disk_space.shutil, "disk_usage", usage)
    target = tmp_path / "new" / "engine"
    with pytest.raises(ValueError, match="安装盘空间不足"):
        disk_space.require_install_space(target)
    disk_space.require_install_space(target, existing=True)
    assert seen == [tmp_path, tmp_path]
    assert not target.exists()


def test_unknown_space_does_not_block(tmp_path, monkeypatch):
    def unavailable(path):
        raise OSError("quota unavailable")

    monkeypatch.setattr(disk_space.shutil, "disk_usage", unavailable)
    disk_space.require_install_space(tmp_path)


@pytest.mark.parametrize("engine", ["kohya", "kohaku_moss"])
def test_no_install_task_or_cleanup_on_low_disk(tmp_path, monkeypatch, engine):
    from importlib import import_module

    installer = import_module(f"mikazuki.engines.{engine}.installer")
    runtime = import_module(f"mikazuki.engines.{engine}.settings").Runtime(tmp_path)
    monkeypatch.setattr(installer, "assert_idle", lambda: None)
    monkeypatch.setattr(disk_space, "available", lambda _: 0)
    runtime.python.parent.mkdir(parents=True)
    runtime.python.write_bytes(b"keep")
    with pytest.raises(ValueError, match="安装盘空间不足"):
        installer.start_install(runtime, repair=True)
    assert runtime.python.read_bytes() == b"keep"
    assert not (tmp_path / "config/autosave").exists()
