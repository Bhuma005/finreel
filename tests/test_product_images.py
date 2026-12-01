"""Tests for dynamic product/story image generation and non-repeating scene visual extraction."""

from __future__ import annotations

import base64
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.vision.product_images import extract_unique_story_visuals, generate_product_image


def test_extract_unique_story_visuals_avoids_repeats() -> None:
    used: set[str] = set()
    c1 = extract_unique_story_visuals(
        "He spent money on expensive phones, shopping, and restaurants.",
        "Spending spree",
        "problem",
        used_themes=used,
    )
    c2 = extract_unique_story_visuals(
        "He invested ₹100 daily and compounded wealth.",
        "Daily savings",
        "concept",
        used_themes=used,
    )
    c3 = extract_unique_story_visuals(
        "Consistency and compound growth made him wealthy.",
        "Discipline wins",
        "example",
        used_themes=used,
    )
    heads1 = [d.get("headline") for t, d, _ in c1 if t == "StoryVisualCard"]
    heads2 = [d.get("headline") for t, d, _ in c2 if t == "StoryVisualCard"]
    heads3 = [d.get("headline") for t, d, _ in c3 if t == "StoryVisualCard"]
    assert "Latest Smartphones & Gadgets" in heads1
    assert "Shopping & Dining Out" in heads1
    assert "₹100/Day Compounding" in heads2
    assert "₹100/Day Compounding" not in heads3


def test_generate_product_image_caches_response(tmp_path: Path) -> None:
    fake_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 1200).decode("ascii")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "candidates": [{"content": {"parts": [{"inlineData": {"data": fake_b64}}]}}]
    }

    with patch("src.vision.product_images.httpx.Client") as mock_cli:
        cli = mock_cli.return_value.__enter__.return_value
        cli.post.return_value = mock_resp

        p1 = generate_product_image("sleek phone", "gadgets_1", cache_dir=tmp_path, api_key="test-key")
        p2 = generate_product_image("sleek phone", "gadgets_1", cache_dir=tmp_path, api_key="test-key")

    assert p1 is not None and p1.is_file()
    assert p1 == p2
    assert cli.post.call_count == 1
