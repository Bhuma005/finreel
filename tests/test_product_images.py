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


def test_build_script_matched_visuals_preserves_full_text_and_bulk_queries() -> None:
    from src.vision.product_images import build_script_matched_visuals

    sentence = (
        "A millionaire walked into a quiet village bank wearing faded clothes "
        "and carrying a basic keypad phone, asking for a small loan."
    )
    cards = build_script_matched_visuals(sentence, "The Humble Visitor", "hook", used_queries=set())
    story_cards = [d for t, d, _ in cards if t == "StoryVisualCard"]
    assert len(story_cards) >= 2
    first = story_cards[0]
    assert first["headline"] == "The Humble Visitor"
    assert first["detail"] == sentence
    assert first["badgeText"] == "HOOK"
    assert len(first["imageQueries"]) >= 2
    assert all("Smartphones" not in d.get("headline", "") for _, d, _ in cards)
    # 50/50 alternation: slot 0 is StoryVisualCard, slot 1 is a motion graph (not StoryVisualCard)
    assert cards[0][0] == "StoryVisualCard"
    assert cards[1][0] != "StoryVisualCard"


def test_conceptual_motion_graphs_for_stories() -> None:
    from src.vision.product_images import build_motion_card_for_sentence

    c_inf, _ = build_motion_card_for_sentence("Inflation quietly steals your purchasing power.", "Inflation Thief", "problem")
    c_inv, _ = build_motion_card_for_sentence("Invest early to grow your wealth over time.", "Grow Wealth", "concept")
    c_myt, _ = build_motion_card_for_sentence("He laughed and judged him by his clothes.", "Quick Judgment", "problem")
    assert c_inf == "BarChart"
    assert c_inv == "LineChart"
    assert c_myt == "MythFact"


def test_lakh_crore_scaling_and_explicit_period() -> None:
    from src.vision.product_images import _extract_number_for_motion, build_motion_card_for_sentence

    assert _extract_number_for_motion("Saved ₹5 lakh in 5 years") == (500_000, "₹")
    assert _extract_number_for_motion("Goal of ₹2 crore") == (20_000_000, "₹")

    comp, data = build_motion_card_for_sentence("Spending ₹200 per month adds up.", "Monthly Leak", "problem")
    assert comp == "CalculatorPanel"
    assert data["resultValue"] == 2400


def test_find_library_photo_for_theme_excludes_used(tmp_path: Path, monkeypatch) -> None:
    from types import SimpleNamespace
    from src.vision.product_images import find_library_photo_for_theme

    p_a = tmp_path / "a.jpg"
    p_b = tmp_path / "b.jpg"
    p_a.write_bytes(b"a")
    p_b.write_bytes(b"b")
    entries = [
        SimpleNamespace(image_path=p_a, theme_tags=["savings", "coins"]),
        SimpleNamespace(image_path=p_b, theme_tags=["savings", "chart"]),
    ]
    monkeypatch.setattr("src.vision.bg_library.load_background_library", lambda _dir: entries)

    p1 = find_library_photo_for_theme("savings", "Money Saved", library_dir=tmp_path)
    assert p1 is not None
    p2 = find_library_photo_for_theme("savings", "Money Saved", library_dir=tmp_path, exclude_paths={p1})
    assert p2 is not None
    assert p1.resolve() != p2.resolve()


def test_clause_split_preserves_indian_numbers_and_abstract_beats_prefer_motion() -> None:
    from src.vision.online_images import build_image_query_from_sentence
    from src.vision.product_images import _extract_clause_points, build_script_matched_visuals

    clauses = _extract_clause_points("I never saw ₹1,000 as pocket money, I saw an opportunity.")
    assert all(not c.startswith("000") for c in clauses)
    assert build_image_query_from_sentence("Five years later, Ravi had nothing", "5 Years Later") == "financial planning notebook"
    cards = build_script_matched_visuals("Five years later, nothing remained.", "5 Years Later", "concept")
    assert cards[0][0] != "StoryVisualCard"



