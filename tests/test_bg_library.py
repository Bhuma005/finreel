"""Tests for local background library (assets/backgrounds/), license validation, and offline rubric selector."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.vision.bg_library import (
    BG_THEMES,
    load_background_library,
    save_to_background_library,
    select_background_from_library,
)
from src.vision.pixabay import PixabayCandidate


def _jpeg_bytes(w: int, h: int, color: tuple[int, int, int] = (20, 24, 32)) -> bytes:
    im = Image.new("RGB", (w, h), color)
    buf = io.BytesIO()
    im.save(buf, format="JPEG")
    return buf.getvalue()


def test_save_to_library_rejects_under_1080_width(tmp_path: Path) -> None:
    cand = PixabayCandidate(
        id=111,
        page_url="https://pixabay.com/photos/small-111/",
        preview_url="https://x/p.jpg",
        large_image_url="https://x/l.jpg",
        width=640,
        height=960,
        tags="gold",
        user="u",
        user_id=1,
    )
    mock_resp = MagicMock()
    mock_resp.content = _jpeg_bytes(640, 960)
    mock_resp.raise_for_status.return_value = None

    with patch("src.vision.bg_library.httpx.Client") as mock_cli:
        mock_cli.return_value.__enter__.return_value.get.return_value = mock_resp
        with pytest.raises(ValueError, match="1080px"):
            save_to_background_library(cand, theme_tag="gold", library_dir=tmp_path)


def test_library_saves_full_license_and_selects_offline(tmp_path: Path) -> None:
    lib_dir = tmp_path / "backgrounds"
    for idx, theme in enumerate(BG_THEMES[:3], 1):
        cand = PixabayCandidate(
            id=500 + idx,
            page_url=f"https://pixabay.com/photos/test-{500 + idx}/",
            preview_url="https://x/p.jpg",
            large_image_url="https://x/l.jpg",
            width=1280,
            height=1920,
            tags=f"{theme}, dark",
            user="creator",
            user_id=2,
        )
        mock_resp = MagicMock()
        mock_resp.content = _jpeg_bytes(1280, 1920, (18 + idx * 5, 22, 30))
        mock_resp.raise_for_status.return_value = None
        with patch("src.vision.bg_library.httpx.Client") as mock_cli:
            mock_cli.return_value.__enter__.return_value.get.return_value = mock_resp
            save_to_background_library(cand, theme_tag=theme, library_dir=lib_dir)

    entries = load_background_library(lib_dir)
    assert len(entries) == 3
    assert (lib_dir / "index.json").is_file()

    # Delete a required license field from one entry and confirm loader rejects it
    lic_p = entries[0].license_path
    meta = json.loads(lic_p.read_text(encoding="utf-8"))
    del meta["sha256"]
    lic_p.write_text(json.dumps(meta), encoding="utf-8")
    assert len(load_background_library(lib_dir)) == 2

    # Offline selection + top-3 contact sheet
    winner, top_3, sheet = select_background_from_library(
        "city skyline investment",
        library_dir=lib_dir,
        qa_dir=tmp_path / "qa_backgrounds",
        history_path=tmp_path / "bg_history.json",
    )
    assert winner.entry.width >= 1080
    assert len(top_3) == 2
    assert sheet.is_file()
