"""Dynamic product/scene visual planner with word-boundary matching, local library fallback, and motion graphics."""

from __future__ import annotations

import base64
import os
import re
from pathlib import Path
from typing import Any

import httpx

IMAGE_MODELS = (
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-lite-image",
)

SUBJECT_RULES: tuple[tuple[tuple[str, ...], str, str, str, str], ...] = (
    (
        ("phone", "phones", "gadget", "gadgets", "iphone", "laptop", "laptops", "mobile"),
        "gadgets",
        "Latest Smartphones & Gadgets",
        "Upgrading devices every year drains compounding cash.",
        "Studio product photography of sleek modern smartphones and smartwatch on a dark slate desk, no text",
    ),
    (
        ("car", "cars", "luxury", "bmw", "mercedes", "sedan"),
        "car",
        "Luxury Car Spend",
        "High EMI and depreciation eat monthly savings.",
        "Sleek dark luxury sedan parked under warm city street lights at night, editorial photography, no text",
    ),
    (
        ("shopping", "restaurant", "dining", "mall", "party", "parties"),
        "party",
        "Shopping & Dining Out",
        "Frequent impulse spending leaves zero surplus.",
        "Aesthetic flat-lay of shopping bags and restaurant dinner table with warm lighting, no text",
    ),
    (
        ("leak", "expense", "expenses", "subscription", "subscriptions", "coffee", "snack", "snacks"),
        "bank",
        "Invisible Daily Leaks",
        "Small untracked spends quietly add up every month.",
        "Minimalist dark desk with coffee cup, bills, and smartphone notification icons, moody lighting, no text",
    ),
    (
        ("tea", "chai", "tea seller"),
        "tea",
        "The Tea Seller's Habit",
        "Small daily discipline builds lasting wealth.",
        "Steaming glass of Indian masala chai on a warm wooden counter with morning sunlight, no text",
    ),
    (
        ("lottery", "jackpot", "windfall"),
        "lottery",
        "Sudden Windfall",
        "Big money without habits disappears fast.",
        "Golden Indian rupee coins and currency notes on a dark desk, dramatic lighting, no text",
    ),
    (
        ("zero", "struggle", "struggling", "debt", "broke"),
        "bank",
        "Empty Savings Trap",
        "High income without investing still leaves stress.",
        "Minimalist dark glass piggy bank and empty wallet on a moody desk, no text",
    ),
    (
        ("crore", "compound", "compounding", "sip", "invest", "investing", "wealth", "discipline", "save", "saving", "savings"),
        "savings",
        "Daily Compounding Growth",
        "Small consistent investments compound into crores over time.",
        "Glowing upward financial growth chart over stacked coins on a dark background, 3D render, no text",
    ),
)


def _has_word(text_low: str, keyword: str) -> bool:
    """Match whole words/phrases only (never match 'tea' inside 'steady' or 'stealing')."""
    return bool(re.search(rf"\b{re.escape(keyword)}\b", text_low))


def _extract_number_for_motion(text: str) -> tuple[int, str] | None:
    """Extract a concrete numeric value (e.g. '12k', '₹100', '10 lakh') for animated motion cards."""
    m = re.search(r"(?:₹\s*)?(\d+(?:,\d+)*(?:\.\d+)?)\s*(k|lakh|lakhs|crore|crores|%)?", text, re.I)
    if not m:
        return None
    raw = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    if unit == "k":
        return int(round(raw * 1000)), "₹"
    if unit in ("lakh", "lakhs"):
        return int(round(raw)), "₹"
    if unit in ("crore", "crores"):
        return int(round(raw)), "₹"
    if unit == "%":
        return int(round(raw)), ""
    return int(round(raw)), "₹"


def build_motion_card_for_sentence(
    english_text: str,
    caption: str,
    beat: str,
    variant_idx: int = 0,
) -> tuple[str, dict[str, Any]]:
    """Build an animated motion-graphic card (CalculatorPanel / FlowDiagram / ProgressRing / LineChart) for a sentence."""
    num_info = _extract_number_for_motion(english_text)
    if num_info and variant_idx % 2 == 0:
        val, prefix = num_info
        if "30" in english_text or "month" in english_text.lower() or "day" in english_text.lower():
            annual = val * 12 if val >= 500 else val * 365
            return "CalculatorPanel", {
                "inputs": [
                    {"label": "Per Period", "value": f"{prefix}{val:,}"},
                    {"label": "Formula", "value": "Daily × 365 / Monthly × 12"},
                ],
                "resultLabel": "Annual Impact",
                "resultValue": annual,
                "resultPrefix": prefix or "₹",
                "assumption": caption,
            }
        return "BigNumber", {
            "value": val,
            "prefix": prefix,
            "suffix": "%" if prefix == "" and "%" in english_text else "",
            "label": caption,
            "sublabel": english_text[:72],
        }

    words = [w.strip(".,!?\"'") for w in english_text.split() if len(w.strip(".,!?\"'")) > 2]
    if variant_idx % 2 == 0:
        return "FlowDiagram", {
            "nodes": [
                {"label": beat.upper(), "sub": " ".join(words[:3]) or caption},
                {"label": "Key Turn", "sub": " ".join(words[3:6]) or "Think Ahead"},
                {"label": "Takeaway", "sub": caption, "highlight": True},
            ]
        }
    pct = 85 if beat in ("cta", "example") else 65
    return "ProgressRing", {
        "percent": pct,
        "label": caption,
        "sublabel": english_text[:72],
    }


def extract_unique_story_visuals(
    english_text: str,
    caption: str,
    beat: str,
    used_themes: set[str] | None = None,
) -> list[tuple[str, dict[str, Any], str]]:
    """Return non-repeating visual cards (StoryVisualCard with online query + motion-graphic cards)."""
    from src.vision.online_images import build_image_query_from_sentence

    low = english_text.lower()
    used = used_themes if used_themes is not None else set()
    cards: list[tuple[str, dict[str, Any], str]] = []

    for kws, theme, head, detail, prompt in SUBJECT_RULES:
        slug = f"{theme}_{abs(hash(head)) % 10000}"
        if any(_has_word(low, k) for k in kws) and head not in used:
            used.add(head)
            cards.append(
                (
                    "StoryVisualCard",
                    {
                        "theme": theme,
                        "headline": head,
                        "detail": detail,
                        "imageSlug": slug,
                        "imageQuery": build_image_query_from_sentence(english_text, head),
                        "imagePrompt": prompt,
                    },
                    head,
                )
            )

    # Always include a script-matched online photo card when no static rule matched
    if not cards:
        q = build_image_query_from_sentence(english_text, caption)
        slug = f"online_{abs(hash(q)) % 100000}"
        if q not in used:
            used.add(q)
            cards.append(
                (
                    "StoryVisualCard",
                    {
                        "theme": "bank" if beat in ("problem", "hook") else "savings",
                        "headline": caption,
                        "detail": english_text[:90],
                        "imageSlug": slug,
                        "imageQuery": q,
                    },
                    caption,
                )
            )

    sentences = [p.strip() for p in english_text.replace("!", ".").split(".") if p.strip()]
    for idx in range(3):
        if len(cards) >= 3:
            break
        sent = sentences[idx] if idx < len(sentences) else english_text
        m_comp, m_data = build_motion_card_for_sentence(sent, caption, beat, variant_idx=idx)
        cards.append((m_comp, m_data, caption))
    return cards[:4]


def find_library_photo_for_theme(
    theme: str,
    headline: str = "",
    library_dir: Path | str = "assets/backgrounds",
) -> Path | None:
    """Match a real local photo from assets/backgrounds/ when Gemini image quota is unavailable."""
    from src.vision.bg_library import load_background_library

    entries = load_background_library(library_dir)
    if not entries:
        return None
    theme_kws = {
        "gadgets": {"computer", "blur", "chart", "data", "modern"},
        "car": {"city", "cityscape", "street", "night", "dark"},
        "party": {"city", "afterglow", "lights", "abstract"},
        "tea": {"brown", "money", "coins", "savings"},
        "lottery": {"coins", "money", "cash", "gold", "bullion"},
        "bank": {"bank", "banking", "building", "architecture", "accounting"},
        "savings": {"chart", "stock", "forex", "coins", "savings", "gold"},
    }.get(theme, {"finance", "money", "chart"})
    terms = theme_kws | {w.lower() for w in headline.split() if len(w) > 3}

    best: tuple[int, Path] | None = None
    for e in entries:
        tag_str = " ".join(e.theme_tags).lower()
        score = sum(1 for t in terms if t in tag_str)
        if best is None or score > best[0]:
            best = (score, e.image_path)
    return best[1] if best else entries[0].image_path


def generate_product_image(
    prompt: str,
    slug: str,
    cache_dir: Path | str = "caches/product_images",
    api_key: str | None = None,
) -> Path | None:
    """Generate and cache a product/scene PNG via Gemini image models; return None if unavailable."""
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", slug)[:48] or "scene"
    out_dir = Path(cache_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{safe_slug}.png"
    if out_path.is_file() and out_path.stat().st_size > 1000:
        return out_path

    key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    if not key:
        return None

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }
    with httpx.Client(timeout=45.0) as client:
        for model in IMAGE_MODELS:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                resp = client.post(url, params={"key": key}, json=payload)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                for cand in data.get("candidates", []):
                    for part in cand.get("content", {}).get("parts", []):
                        inline = part.get("inlineData") or part.get("inline_data")
                        if inline and inline.get("data"):
                            out_path.write_bytes(base64.b64decode(inline["data"]))
                            return out_path
            except Exception:
                continue
    return None
