from mikazuki.update_check import (
    _has_stable_update,
    _pick_latest_stable,
    is_prerelease_version,
    is_stable_version,
)


def test_is_stable_version():
    assert is_stable_version("3.0.0")
    assert is_stable_version("v3.0.0")
    assert not is_stable_version("3.0.0-alpha")
    assert not is_stable_version("v3.0.0-rc.1")
    assert not is_stable_version("2.9.2-beta.1")


def test_is_prerelease_version():
    assert is_prerelease_version("3.0.0-alpha")
    assert is_prerelease_version("v2.9.2-beta.1")
    assert not is_prerelease_version("3.0.0")
    assert not is_prerelease_version("v3.0.1")


def test_has_stable_update_from_preview_to_same_base():
    assert _has_stable_update("3.0.0-alpha", "3.0.0")
    assert _has_stable_update("3.0.0-rc.1", "3.0.0")
    assert not _has_stable_update("3.0.0", "3.0.0")
    assert _has_stable_update("2.9.1", "3.0.0")


def test_pick_latest_stable_skips_prerelease():
    releases = [
        {"tag_name": "v3.0.0-alpha", "prerelease": True, "draft": False, "html_url": "a", "body": "pre"},
        {"tag_name": "v3.0.0", "prerelease": False, "draft": False, "html_url": "b", "body": "stable"},
        {"tag_name": "v2.9.1", "prerelease": False, "draft": False, "html_url": "c", "body": "old"},
    ]
    picked = _pick_latest_stable(releases)
    assert picked is not None
    assert picked["tag_name"] == "v3.0.0"


def test_stable_channel_compares_versions_not_publish_order():
    releases = [{"tag_name": tag} for tag in ("v3.1.0", "v3.3.0-dev", "v3.10.0", "v3.9.0")]
    releases.extend([{"tag_name": "v4.0.0", "draft": True}, {"tag_name": "v3.11.0", "prerelease": True}])
    assert _pick_latest_stable(releases)["tag_name"] == "v3.10.0"
    assert not _has_stable_update("unknown", "3.1.0")
    assert not _has_stable_update("v3.5.0", "3.1.0")


def test_installed_version_and_launcher_are_independent(tmp_path, monkeypatch):
    import mikazuki.update_check as uc
    monkeypatch.setattr(uc, "__file__", str(tmp_path / "mikazuki" / "update_check.py"))
    monkeypatch.setenv("NEXT_TRAINER_DESKTOP_SERVICE", "1")
    monkeypatch.setenv("NEXT_TRAINER_BUNDLE_TAG", "v3.4.0")
    (tmp_path / "VERSION").write_text("3.5.0", encoding="utf-8-sig")
    assert uc.version_info() == {"version": "3.5.0", "launcher_version": "v3.4.0"}
    monkeypatch.delenv("NEXT_TRAINER_DESKTOP_SERVICE")
    assert uc.version_info() == {"version": "3.5.0"}


def test_cached_release_is_compared_to_current_installation(tmp_path, monkeypatch):
    import mikazuki.update_check as uc
    monkeypatch.setattr(uc, "_cache_file", tmp_path / "cache.json")
    uc._save_cache({"latest": "3.4.0", "ts": uc.time.time()})
    monkeypatch.setattr(uc, "local_version", lambda: "3.1.0")
    assert uc.check_update()["has_update"]
    monkeypatch.setattr(uc, "local_version", lambda: "3.5.0")
    assert not uc.check_update()["has_update"]


def test_packaged_core_version_is_independent_of_launcher_tag(tmp_path, monkeypatch):
    import mikazuki.update_check as uc
    package = tmp_path / "mikazuki"
    package.mkdir()
    (package / "VERSION").write_text("3.5.0", encoding="utf8")
    monkeypatch.setattr(uc, "__file__", str(package / "update_check.py"))
    monkeypatch.setenv("NEXT_TRAINER_DESKTOP_SERVICE", "1")
    monkeypatch.setenv("NEXT_TRAINER_BUNDLE_TAG", "v3.4.0")
    assert uc.version_info() == {"version": "3.5.0", "launcher_version": "v3.4.0"}
