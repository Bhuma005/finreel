"""Automated script-wise online image fetcher using Openverse API (CC0/CC-BY/PDM, no API key required)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx

OPENVERSE_API = "https://api.openverse.org/v1/images/"
USER_AGENT = "FinReelLocalStudio/1.0 (https://github.com/Bhuma005/finreel)"

ALLOWED_LICENSES = {"cc0", "pdm", "by", "by-sa"}

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "about", "asked",
    "said", "told", "when", "then", "they", "them", "their", "there", "have", "has",
    "had", "was", "were", "are", "but", "not", "you", "your", "his", "her", "she",
    "him", "who", "what", "why", "how", "dont", "don't", "judge", "books", "cover",
    "one", "day", "man", "woman", "friend", "friends", "same", "just", "even",
    "revealed", "assumed", "identity", "looked", "saw",
}


def build_image_query_from_sentence(english_text: str, caption: str = "") -> str:
    """Extract 2-3 concrete visual search terms from a narration sentence."""
    words = re.findall(r"[a-zA-Z]{3,}", f"{english_text} {caption}".lower())
    chosen: list[str] = []
    for w in words:
        if w not in STOPWORDS and w not in chosen:
            chosen.append(w)
        if len(chosen) >= 3:
            break
    return " ".join(chosen) if chosen else "finance savings"


def fetch_online_scene_image(
    query: str,
    slug: str,
    cache_dir: Path | str = "caches/online_images",
) -> tuple[Path, Path] | None:
    """Search Openverse for a real CC0/CC-BY/PDM photo matching `query`, download and cache locally."""
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", slug)[:48] or "scene"
    out_dir = Path(cache_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    img_path = out_dir / f"{safe_slug}.jpg"
    meta_path = out_dir / f"{safe_slug}.license.json"
    if img_path.is_file() and meta_path.is_file() and img_path.stat().st_size > 2000:
        return img_path, meta_path

    params = {
        "q": query,
        "license_type": "commercial",
        "page_size": 8,
    }
    headers = {"User-Agent": USER_AGENT}
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers) as client:
            resp = client.get(OPENVERSE_API, params=params)
            if resp.status_code != 200:
                return None
            results = resp.json().get("results") or []
            for item in results:
                lic = str(item.get("license", "")).lower()
                if lic not in ALLOWED_LICENSES:
                    continue
                w = int(item.get("width") or 0)
                h = int(item.get("height") or 0)
                if w < 640 or h < 400:
                    continue
                dl_url = item.get("url") or item.get("thumbnail")
                if not dl_url:
                    continue
                img_resp = client.get(dl_url)
                if img_resp.status_code != 200 or len(img_resp.content) < 2000:
                    continue
                ctype = img_resp.headers.get("content-type", "").lower()
                if "image" not in ctype and not str(dl_url).lower().endswith((".jpg", ".jpeg", ".png")):
                    continue
                img_path.write_bytes(img_resp.content)
                creator = str(item.get("creator") or "Openverse Contributor").strip()
                meta = {
                    "provider": "Openverse",
                    "title": str(item.get("title") or query),
                    "page_url": str(item.get("foreign_landing_url") or dl_url),
                    "license": lic.upper(),
                    "attribution": f"\"{item.get('title', query)}\" by {creator} ({lic.upper()}) via Openverse",
                    "query": query,
                    "width": w,
                    "height": h,
                }
                meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
                return img_path, meta_path
    except Exception:
        return None
    return None
