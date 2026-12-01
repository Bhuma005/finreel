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
    assert "Daily Compounding Growth" in heads2
    assert "Daily Compounding Growth" not in heads3


def test_word_boundary_prevents_tea_false_match() -> None:
    c = extract_unique_story_visuals(
        "Steady savings and stealing small leaks matter.",
        "Steady growth",
        "concept",
        used_themes=set(),
    )
    themes = [d.get("theme") for t, d, _ in c if t == "StoryVisualCard"]
    assert "tea" not in themes


def test_online_image_query_builder_and_fetch_mock(tmp_path: Path) -> None:
    from src.vision.online_images import build_image_query_from_sentence, fetch_online_scene_image

    q = build_image_query_from_sentence("He saw old shoes and assumed he was poor.")
    assert "old" in q and "shoes" in q

    search_resp = MagicMock()
    search_resp.status_code = 200
    search_resp.json.return_value = {
        "results": [
            {
                "title": "Old Shoes",
                "license": "by",
                "width": 1024,
                "height": 768,
                "url": "https://example.org/shoes.jpg",
                "foreign_landing_url": "https://example.org/page",
                "creator": "Alice",
            }
        ]
    }
    img_resp = MagicMock()
    img_resp.status_code = 200
    img_resp.headers = {"content-type": "image/jpeg"}
    img_resp.content = b"\xff\xd8\xff" + b"0" * 3000

    with patch("src.vision.online_images.httpx.Client") as mock_cli:
        cli = mock_cli.return_value.__enter__.return_value
        cli.get.side_effect = [search_resp, img_resp]
        res = fetch_online_scene_image(q, "shoes_1", cache_dir=tmp_path)

    assert res is not None
    assert res[0].is_file() and res[1].is_file()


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
