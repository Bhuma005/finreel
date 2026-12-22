"""Dynamic product/scene visual planner with word-boundary matching, local library fallback, and motion graphics."""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import re
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)


def _stable_hash(text: str, length: int = 8) -> str:
    """Return a deterministic short hex digest across Python process restarts."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:length]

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
    """Extract a concrete numeric value (preferring ₹ or % amounts over bare day/year counts)."""
    m = re.search(r"₹\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(k|lakh|lakhs|crore|crores)?", text, re.I)
    if not m:
        m = re.search(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(k|lakh|lakhs|crore|crores|%)", text, re.I)
    if not m:
        m = re.search(r"(?:₹\s*)?(\d+(?:,\d+)*(?:\.\d+)?)\s*(k|lakh|lakhs|crore|crores|%)?", text, re.I)
    if not m:
        return None
    raw = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    if unit == "k":
        return int(round(raw * 1000)), "₹"
    if unit in ("lakh", "lakhs"):
        return int(round(raw * 100_000)), "₹"
    if unit in ("crore", "crores"):
        return int(round(raw * 10_000_000)), "₹"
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
        low_t = english_text.lower()
        is_daily = any(k in low_t for k in ("daily", "per day", "every day", "/day"))
        is_weekly = any(k in low_t for k in ("weekly", "per week", "every week", "/week"))
        is_monthly = any(k in low_t for k in ("monthly", "per month", "every month", "/mo", "/month"))
        if is_daily or is_weekly or is_monthly:
            mult, formula_lbl = (
                (365, "Daily × 365") if is_daily else ((52, "Weekly × 52") if is_weekly else (12, "Monthly × 12"))
            )
            annual = val * mult
            return "CalculatorPanel", {
                "inputs": [
                    {"label": "Per Period", "value": f"{prefix}{val:,}"},
                    {"label": "Formula", "value": formula_lbl},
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
            "sublabel": " ".join(english_text.strip().split()[:6]),
        }

    low = english_text.lower()
    if any(k in low for k in ("inflation", "vanish", "purchas", "steal", "erode", "cost", "skyrocket")):
        return "BarChart", {
            "items": [
                {"label": "Year 1", "value": 100, "displayValue": "100%"},
                {"label": "Year 5", "value": 74, "displayValue": "74%"},
                {"label": "Year 10", "value": 54, "displayValue": "54%", "highlight": True},
            ],
            "caption": caption,
        }
    if any(k in low for k in ("invest", "compound", "grow", "wealth", "millionaire", "crore", "journey")):
        return "LineChart", {
            "points": [
                {"year": "Year 1", "value": 10, "display": "1×"},
                {"year": "Year 5", "value": 24, "display": "2.4×"},
                {"year": "Year 10", "value": 56, "display": "5.6×"},
            ],
            "caption": caption,
        }
    if any(k in low for k in ("judge", "reject", "laugh", "appear", "clothes", "invisible", "pretend")):
        return "MythFact", {
            "myth": "Spending shows real wealth",
            "fact": caption if len(caption) > 12 else "True wealth is built quietly",
        }

    clauses = _extract_clause_points(english_text)
    if len(clauses) >= 2 and variant_idx % 2 == 0:
        return "StepList", {
            "steps": [{"num": str(idx + 1), "title": " ".join(c.split()[:6])} for idx, c in enumerate(clauses[:3])],
        }
    if num_info:
        val, prefix = num_info
        return "BigNumber", {
            "value": val,
            "prefix": prefix,
            "suffix": "%" if prefix == "" and "%" in english_text else "",
            "label": caption,
            "sublabel": " ".join((clauses[0] if clauses else caption).split()[:6]),
        }
    pct = 85 if beat in ("cta", "example") else 65
    return "ProgressRing", {
        "percent": pct,
        "label": caption,
        "sublabel": " ".join((clauses[0] if clauses else caption).split()[:6]),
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
        slug = f"{theme}_{_stable_hash(head, 6)}"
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
        slug = f"online_{_stable_hash(q, 8)}"
        if q not in used:
            used.add(q)
            cards.append(
                (
                    "StoryVisualCard",
                    {
                        "theme": "bank" if beat in ("problem", "hook") else "savings",
                        "headline": caption,
                        "detail": english_text.strip(),
                        "badgeText": beat.upper(),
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


def _extract_clause_points(english_text: str) -> list[str]:
    """Split a narration sentence into clean readable key points without breaking inside numbers like ₹1,000."""
    raw_parts = [p.strip(" .,;:") for p in re.split(r"(?<!\d),(?!\d)|;+|\band\b", english_text) if len(p.strip()) > 12]
    return [p[0].upper() + p[1:] if p else p for p in raw_parts[:3]]


def build_script_matched_visuals(
    english_text: str,
    caption: str,
    beat: str,
    used_queries: set[str] | None = None,
) -> list[tuple[str, dict[str, Any], str]]:
    """Build voice-matched StoryVisualCards and motion cards, preferring motion cards for abstract beats."""
    from src.vision.online_images import CONCRETE_VISUAL_TERMS, build_image_queries_for_sentence

    words_low = set(re.findall(r"[a-zA-Z]{3,}", f"{english_text} {caption}".lower()))
    has_concrete_visual = any(w in CONCRETE_VISUAL_TERMS for w in words_low)

    queries = build_image_queries_for_sentence(english_text, caption, count=3)
    used = used_queries if used_queries is not None else set()
    primary_q = next((q for q in queries if q not in used), None)
    if primary_q is None:
        # Keep recurring finance topics visually fresh when every base query was
        # used by a recent reel. The composition suffix becomes part of the
        # query history and prevents an identical stock search.
        primary_q = f"{queries[0]} alternate editorial composition {len(used) + 1}"
    used.add(primary_q)

    clauses = _extract_clause_points(english_text)
    theme = "bank" if beat in ("problem", "hook") else "savings"
    cards: list[tuple[str, dict[str, Any], str]] = [
        (
            "StoryVisualCard",
            {
                "theme": theme,
                "badgeText": beat.upper(),
                "headline": caption,
                "detail": english_text.strip(),
                "keyPoints": clauses,
                "imageSlug": f"bulk_{_stable_hash(primary_q + beat, 8)}",
                "imageQuery": primary_q,
                "imageQueries": queries,
            },
            caption,
        )
    ]

    # Alternate 50/50: Photo -> Motion Graph -> Photo -> Motion Graph (prefer Motion Graph first if abstract)
    m_comp, m_data = build_motion_card_for_sentence(english_text, caption, beat, variant_idx=0)
    if not has_concrete_visual:
        cards.insert(0, (m_comp, m_data, caption))
    else:
        cards.append((m_comp, m_data, caption))

    if len(queries) >= 2:
        sec_q = next((q for q in queries[1:] if q not in used), queries[1])
        used.add(sec_q)
        cards.append(
            (
                "StoryVisualCard",
                {
                    "theme": theme,
                    "badgeText": beat.upper(),
                    "headline": clauses[1] if len(clauses) > 1 else caption,
                    "detail": english_text.strip(),
                    "keyPoints": clauses,
                    "imageSlug": f"bulk_{_stable_hash(sec_q + english_text[:20], 8)}",
                    "imageQuery": sec_q,
                    "imageQueries": list(reversed(queries)),
                },
                clauses[1] if len(clauses) > 1 else caption,
            )
        )

    m_comp2, m_data2 = build_motion_card_for_sentence(english_text, caption, beat, variant_idx=1)
    if m_comp2 != m_comp:
        cards.append((m_comp2, m_data2, caption))
    return cards[:4]


def find_library_photo_for_theme(
    theme: str,
    headline: str = "",
    library_dir: Path | str = "assets/backgrounds",
    detail: str = "",
    exclude_paths: set[Path] | None = None,
) -> Path | None:
    """Match a real unused local photo from assets/backgrounds/ using theme, headline, and detail."""
    from src.vision.bg_library import load_background_library

    entries = load_background_library(library_dir)
    if not entries:
        return None
    excluded = {p.resolve() for p in (exclude_paths or set())}
    pool = [e for e in entries if e.image_path.resolve() not in excluded] or entries

    theme_kws = {
        "gadgets": {"computer", "blur", "chart", "data", "modern"},
        "car": {"city", "cityscape", "street", "night", "dark"},
        "party": {"city", "afterglow", "lights", "abstract"},
        "tea": {"brown", "money", "coins", "savings"},
        "lottery": {"coins", "money", "cash", "gold", "bullion"},
        "bank": {"bank", "banking", "building", "architecture", "accounting"},
        "savings": {"chart", "stock", "forex", "coins", "savings", "gold"},
    }.get(theme, {"finance", "money", "chart"})
    terms = theme_kws | {w.lower() for w in re.findall(r"[a-zA-Z]{4,}", f"{headline} {detail}")}

    best: tuple[int, Path] | None = None
    for e in pool:
        tag_str = " ".join(e.theme_tags).lower()
        score = sum(1 for t in terms if t in tag_str)
        if best is None or score > best[0]:
            best = (score, e.image_path)
    return best[1] if best else pool[0].image_path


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
                resp = client.post(url, headers={"x-goog-api-key": key}, json=payload)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                for cand in data.get("candidates", []):
                    for part in cand.get("content", {}).get("parts", []):
                        inline = part.get("inlineData") or part.get("inline_data")
                        if inline and inline.get("data"):
                            out_path.write_bytes(base64.b64decode(inline["data"]))
                            return out_path
            except Exception as exc:
                logger.warning("Gemini image generation failed for %s: %s", model, type(exc).__name__)
                continue
    return None
