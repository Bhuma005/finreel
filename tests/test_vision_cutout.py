"""Unit tests for photo validation and cutout subject checks."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from src.vision.cutout import validate_cutout_subject, validate_photo


def test_validate_photo_accepts_valid_image(tmp_path: Path) -> None:
    p = tmp_path / "portrait.jpg"
    Image.new("RGB", (640, 640), color=(40, 60, 80)).save(p)
    info = validate_photo(p)
    assert info.width == 640
    assert info.height == 640


def test_validate_photo_rejects_missing_and_small(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        validate_photo(tmp_path / "missing.jpg")

    small = tmp_path / "small.png"
    Image.new("RGB", (320, 320), color=(10, 10, 10)).save(small)
    with pytest.raises(ValueError, match="too small"):
        validate_photo(small)


def test_validate_cutout_subject_accepts_centered_subject() -> None:
    rgba = np.zeros((200, 200, 4), dtype=np.uint8)
    rgba[40:180, 60:140, :3] = 200
    rgba[40:180, 60:140, 3] = 255
    coverage = validate_cutout_subject(Image.fromarray(rgba, mode="RGBA"))
    assert 0.25 <= coverage <= 0.35


def test_validate_cutout_subject_rejects_empty_and_full_frame() -> None:
    empty = Image.fromarray(np.zeros((200, 200, 4), dtype=np.uint8), mode="RGBA")
    with pytest.raises(ValueError, match="No clear subject"):
        validate_cutout_subject(empty)

    full = np.full((200, 200, 4), 255, dtype=np.uint8)
    with pytest.raises(ValueError, match="isolate subject"):
        validate_cutout_subject(Image.fromarray(full, mode="RGBA"))
