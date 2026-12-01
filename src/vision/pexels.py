"""Pexels API stock media fetcher, 0-100 scorer, and qa_backgrounds contact sheet builder."""

from __future__ import annotations

import io
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

import httpx
from PIL import Image, ImageDraw

REJECT_KEYWORDS = (
    "person",
    "people",
    "man",
    "woman",
    "portrait",
    "face",
    "crowd",
    "child",
    "girl",
    "boy",
    "selfie",
    "logo",
    "brand",
    "watermark",
    "trademark",
    "signage",
    "text",
    "ai generated",
    "ai-generated",
    "midjourney",
    "stable diffusion",
    "dall-e",
    "generated",
)


@dataclass(frozen=True)
class ScoredPexelsPhoto:
    pexels_id: int
    score: float
    breakdown: dict[str, float]
    photographer: str
    photographer_url: str
    photo_url: str
    src_url: str
    preview_url: str
    alt: str
    width: int
    height: int


def is_stock_media_enabled() -> bool:
    """Stock media is opt-in via ENABLE_STOCK_MEDIA=true or PEXELS_API_KEY."""
    return os.environ.get("ENABLE_STOCK_MEDIA", "false").strip().lower() in ("1", "true", "yes")


def build_pexels_query_from_idea(idea: str) -> str:
    """Derive a clean, people-free finance background search query from a video idea."""
    tokens = [w.lower() for w in re.findall(r"[a-zA-Z]{3,}", idea)]
    stop = {"the", "and", "for", "with", "from", "into", "that", "this", "what", "how"}
    keywords = [t for t in tokens if t not in stop][:3]
    base = " ".join(keywords) if keywords else "finance"
    return f"{base} dark abstract desk coins minimal"


def is_rejected_pexels_photo(photo: dict) -> str | None:
    """Return rejection reason if photo has <1080px width, non-portrait, people, logos, or AI."""
    w = int(photo.get("width", 0))
    h = int(photo.get("height", 0))
    if w < 1080 or h < w:
        return f"resolution/orientation ({w}x{h})"
    haystack = " ".join(
        [
            str(photo.get("alt", "")),
            str(photo.get("url", "")),
            str(photo.get("photographer", "")),
        ]
    ).lower()
    for kw in REJECT_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", haystack):
            return f"rejected keyword '{kw}'"
    return None


def score_pexels_photo(
    photo: dict,
    image_bytes: bytes,
    query_terms: list[str],
) -> ScoredPexelsPhoto:
    """Score a candidate 0-100: relevance 35, clear space 25, dark/low-contrast 20, palette 10, res/sharp 10."""
    import numpy as np

    with Image.open(io.BytesIO(image_bytes)) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=np.float32)

    h_img, w_img = rgb.shape[:2]
    gray = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

    # 1. Relevance (0-35)
    alt = str(photo.get("alt", "")).lower()
    url = str(photo.get("url", "")).lower()
    hits = sum(1 for t in query_terms if t and (t in alt or t in url))
    relevance = min(35.0, 14.0 + hits * 7.0)

    # 2. Clear space where cutout sits (bottom 55% edge smoothness, 0-25)
    bottom = gray[int(h_img * 0.45) :, :]
    gx = np.abs(np.diff(bottom, axis=1)).mean() if bottom.shape[1] > 1 else 20.0
    clear_space = max(0.0, min(25.0, 25.0 - gx * 0.65))

    # 3. Dark or low contrast (0-20)
    mean_luma = float(gray.mean())
    std_luma = float(gray.std())
    dark_pts = max(0.0, min(12.0, (165.0 - mean_luma) / 10.0))
    low_contrast_pts = max(0.0, min(8.0, (75.0 - std_luma) / 6.0))
    dark_low_contrast = dark_pts + low_contrast_pts

    # 4. Palette harmony (0-10): avoid neon oversaturation
    sat = (rgb.max(axis=2) - rgb.min(axis=2)).mean()
    palette = max(0.0, min(10.0, 10.0 - max(0.0, sat - 65.0) * 0.12))

    # 5. Resolution & sharpness (0-10)
    pw = int(photo.get("width", w_img))
    ph = int(photo.get("height", h_img))
    res_pts = 5.0 if (pw >= 1080 and ph >= 1920) else 3.0
    lap_approx = float(np.abs(np.diff(gray, n=2, axis=0)).mean())
    sharp_pts = min(5.0, lap_approx * 0.45)
    res_sharp = res_pts + sharp_pts

    total = round(relevance + clear_space + dark_low_contrast + palette + res_sharp, 1)
    breakdown = {
        "relevance": round(relevance, 1),
        "clear_space": round(clear_space, 1),
        "dark_low_contrast": round(dark_low_contrast, 1),
        "palette": round(palette, 1),
        "res_sharp": round(res_sharp, 1),
    }
    return ScoredPexelsPhoto(
        pexels_id=int(photo["id"]),
        score=total,
        breakdown=breakdown,
        photographer=str(photo.get("photographer", "Unknown")),
        photographer_url=str(photo.get("photographer_url", "")),
        photo_url=str(photo.get("url", "")),
        src_url=str(photo["src"].get("large2x") or photo["src"].get("original")),
        preview_url=str(photo["src"].get("medium") or photo["src"].get("small")),
        alt=str(photo.get("alt", "")),
        width=pw,
        height=ph,
    )


def save_pexels_contact_sheet(
    scored: list[tuple[ScoredPexelsPhoto, bytes]],
    out_path: Path | str,
) -> Path:
    """Save a contact sheet of the top 5 scored Pexels candidates."""
    top = scored[:5]
    tile_w, tile_h = 260, 420
    sheet = Image.new("RGB", (tile_w * max(1, len(top)), tile_h + 64), (20, 21, 27))
    draw = ImageDraw.Draw(sheet)
    for idx, (cand, img_bytes) in enumerate(top):
        with Image.open(io.BytesIO(img_bytes)) as im:
            thumb = im.convert("RGB").resize((tile_w - 16, tile_h - 16))
        sheet.paste(thumb, (idx * tile_w + 8, 8))
        label = f"#{idx + 1} ID:{cand.pexels_id} ({cand.score}/100)"
        draw.text((idx * tile_w + 12, tile_h + 12), label, fill=(247, 245, 240))
    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_p)
    return out_p


def pick_best_pexels_background(
    idea: str,
    cache_dir: Path | str = "caches/stock",
    qa_dir: Path | str = "outputs/sip_vs_rd/qa_backgrounds",
    history_path: Path | str = "caches/stock/history.json",
    api_key: str | None = None,
) -> tuple[Path, Path, ScoredPexelsPhoto, Path] | None:
    """Auto-pick top scored Pexels portrait photo (no repeat in last 10 videos) or return None if key missing."""
    key = (api_key or os.environ.get("PEXELS_API_KEY", "")).strip()
    if not key:
        return None

    query = build_pexels_query_from_idea(idea)
    terms = [t for t in query.lower().split() if len(t) >= 3]
    hist_p = Path(history_path)
    recent_ids: set[int] = set()
    history_list: list[int] = []
    if hist_p.is_file():
        try:
            history_list = [int(x) for x in json.loads(hist_p.read_text(encoding="utf-8"))]
            recent_ids = set(history_list[-10:])
        except (json.JSONDecodeError, OSError, ValueError):
            history_list = []

    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        resp = client.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": key},
            params={"query": query, "orientation": "portrait", "per_page": 15},
        )
        resp.raise_for_status()
        photos = resp.json().get("photos", [])

        scored: list[tuple[ScoredPexelsPhoto, bytes]] = []
        for p in photos:
            if int(p.get("id", -1)) in recent_ids:
                continue
            if is_rejected_pexels_photo(p):
                continue
            prev_resp = client.get(p["src"]["medium"])
            prev_resp.raise_for_status()
            cand = score_pexels_photo(p, prev_resp.content, terms)
            scored.append((cand, prev_resp.content))

        if not scored:
            raise ValueError(f"No suitable non-repeating Pexels portrait candidates for '{query}'.")

        scored.sort(key=lambda item: item[0].score, reverse=True)
        contact_path = save_pexels_contact_sheet(scored, Path(qa_dir) / "contact_sheet.png")
        winner, _ = scored[0]

        out_dir = Path(cache_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        img_path = out_dir / f"pexels_{winner.pexels_id}.jpg"
        meta_path = out_dir / f"pexels_{winner.pexels_id}.license.json"
        if not img_path.is_file():
            full_resp = client.get(winner.src_url)
            full_resp.raise_for_status()
            img_path.write_bytes(full_resp.content)

    license_meta = {
        "source": "Pexels API",
        "license": "Pexels License (free for commercial use with attribution; no standalone resale)",
        "attribution": f"Photo by {winner.photographer} on Pexels",
        "photographer_url": winner.photographer_url,
        "photo_url": winner.photo_url,
        "pexels_id": winner.pexels_id,
        "score": winner.score,
        "score_breakdown": winner.breakdown,
    }
    meta_path.write_text(json.dumps(license_meta, indent=2), encoding="utf-8")
    hist_p.parent.mkdir(parents=True, exist_ok=True)
    hist_p.write_text(json.dumps((history_list + [winner.pexels_id])[-20:], indent=2), encoding="utf-8")
    return img_path, meta_path, winner, contact_path


def fetch_pexels_photo(
    query: str,
    cache_dir: Path | str = "caches/stock",
    api_key: str | None = None,
) -> tuple[Path, Path]:
    """Legacy wrapper: fetch one portrait photo via Pexels API."""
    if not is_stock_media_enabled():
        raise RuntimeError("Stock media is disabled (set ENABLE_STOCK_MEDIA=true to opt in).")
    res = pick_best_pexels_background(query, cache_dir=cache_dir, api_key=api_key)
    if res is None:
        raise ValueError("PEXELS_API_KEY is not set.")
    return res[0], res[1]
