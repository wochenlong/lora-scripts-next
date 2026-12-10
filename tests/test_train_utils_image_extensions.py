"""Regression coverage for flat WebP/BMP datasets (#522)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mikazuki.utils import train_utils


@pytest.mark.parametrize("recursive", [False, True])
@pytest.mark.parametrize("limit", [None, 200, 2])
def test_all_dataset_extensions_are_counted(tmp_path, recursive, limit):
    suffixes = [".jpg", ".jpeg", ".png", ".webp", ".WEBP", ".bmp", ".BMP", ".PnG"]
    for index, suffix in enumerate(suffixes):
        (tmp_path / f"{index}{suffix}").touch()
    (tmp_path / "caption.txt").touch()
    (tmp_path / "folder.webp").mkdir()
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "image.webp").touch()
    found = train_utils.get_total_images(str(tmp_path), recursive=recursive, limit=limit)
    expected = len(suffixes) + int(recursive)
    assert len(found) == (min(expected, limit) if limit is not None else expected)
    assert len(set(found)) == len(found)
    assert all(Path(p).is_file() for p in found)
    if not recursive:
        assert all(Path(p).parent == tmp_path for p in found)


@pytest.mark.parametrize("suffix", [".webp", ".WEBP", ".bmp", ".BMP"])
def test_flat_dataset_can_be_auto_organized(tmp_path, suffix):
    (tmp_path / ("image" + suffix)).touch()
    (tmp_path / "image.txt").write_text("caption", encoding="utf-8")
    assert train_utils.validate_data_dir(str(tmp_path), auto_organize=True)
    subsets = [p for p in tmp_path.iterdir() if p.is_dir()]
    assert len(subsets) == 1
    assert (subsets[0] / ("image" + suffix)).is_file()
    assert (subsets[0] / "image.txt").is_file()


@pytest.mark.parametrize("limit", [None, 0, -1, 200])
def test_missing_directory_returns_no_images(tmp_path, limit):
    assert train_utils.get_total_images(str(tmp_path / "missing"), limit=limit) == []
