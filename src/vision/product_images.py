"""Dynamic product and story-scene image generator using Gemini image models with local caching."""

from __future__ import annotations

import base64
import os
import re
from pathlib import Path

import httpx

IMAGE_MODELS = (
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-lite-image",
)

SUBJECT_RULES: tuple[tuple[tuple[str, ...], str, str, str, str], ...] = (
    (
        ("phone", "gadget", "iphone", "laptop", "mobile"),
        "gadgets",
        "Latest Smartphones & Gadgets",
        "Upgrading phones every year drains compounding cash.",
        "Studio product photography of sleek modern smartphones, wireless earbuds, and smartwatch on a dark slate desk, moody rim lighting, no text, no watermarks",
    ),
    (
        ("car", "luxury", "bmw", "mercedes"),
        "car",
        "Luxury Car Spend",
        "High EMI and depreciation eat monthly savings.",
        "Sleek dark luxury sedan parked under warm city street lights at night, cinematic editorial photography, no text, no license plate text",
    ),
    (
        ("shopping", "restaurant", "dining", "mall", "party", "parties"),
        "party",
        "Shopping & Dining Out",
        "Frequent impulse spending leaves zero surplus.",
        "Aesthetic flat-lay of luxury shopping bags and restaurant dinner table with warm ambient lighting, editorial photography, no text, no logos",
    ),
    (
        ("tea", "chai", "coffee"),
        "tea",
        "The Tea Seller's Habit",
        "Small daily discipline builds lasting wealth.",
        "Steaming glass of Indian masala chai on a warm wooden counter with morning sunlight, cinematic photography, no text",
    ),
    (
        ("lottery", "jackpot", "windfall"),
        "lottery",
        "Sudden Windfall",
        "Big money without habits disappears fast.",
        "Golden Indian rupee coins and crisp currency notes scattered on a dark desk, dramatic studio lighting, no text",
    ),
    (
        ("bank", "zero", "struggl", "debt"),
        "bank",
        "Empty Savings Trap",
        "High salary with zero investing still leaves stress.",
        "Minimalist dark glass piggy bank and empty wallet on a moody desk, cinematic lighting, no text",
    ),
    (
        ("crore", "compound", "sip", "invest", "wealth", "disciplin", "save", "saving"),
        "savings",
        "₹100/Day Compounding",
        "Small daily investments grow into crores over time.",
        "Glowing upward financial growth chart hologram rising over stacked silver and gold coins on a dark background, clean 3D render, no text",
    ),
)


def extract_unique_story_visuals(
    english_text: str,
    caption: str,
    beat: str,
    used_themes: set[str] | None = None,
) -> list[tuple[str, dict[str, str], str]]:
    """Return non-repeating visual cards for a scene, preferring unused product/scene themes."""
    low = english_text.lower()
    used = used_themes if used_themes is not None else set()
    cards: list[tuple[str, dict[str, str], str]] = []

    for kws, theme, head, detail, prompt in SUBJECT_RULES:
        slug = f"{theme}_{abs(hash(head)) % 10000}"
        if any(k in low for k in kws) and head not in used:
            used.add(head)
            cards.append(
                (
                    "StoryVisualCard",
                    {
                        "theme": theme,
                        "headline": head,
                        "detail": detail,
                        "imageSlug": slug,
                        "imagePrompt": prompt,
                    },
                    head,
                )
            )

    sentences = [p.strip() for p in english_text.replace("!", ".").split(".") if p.strip()]
    if len(cards) < 2:
        cards.append(
            (
                "TermCard",
                {
                    "term": beat.upper(),
                    "expansion": caption,
                    "meaning": sentences[0] if sentences else english_text,
                },
                caption,
            )
        )
    if len(cards) < 3:
        cards.append(
            (
                "Checklist",
                {
                    "items": [
                        (sentences[0][:44] if sentences else caption),
                        (sentences[-1][:44] if len(sentences) > 1 else english_text[:44]),
                    ]
                },
                caption,
            )
        )
    return cards[:4]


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
