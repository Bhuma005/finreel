"""Automated script-wise online image fetcher using Openverse API (CC0/CC-BY/PDM, no API key required)."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

OPENVERSE_API = "https://api.openverse.org/v1/images/"
USER_AGENT = "FinReelLocalStudio/1.0 (https://github.com/Bhuma005/finreel)"

ALLOWED_LICENSES = {"cc0", "pdm", "by"}

_PEOPLE_LOGO_BLOCKLIST = {
    "portrait", "headshot", "selfie", "face", "faces", "man", "woman", "people",
    "person", "human", "couple", "model", "actor", "actress", "ceo", "businessman",
    "businesswoman", "logo", "logos", "trademark", "brand", "watermark", "emblem",
}


def _has_people_or_logo_metadata(item: dict) -> bool:
    """Reject Openverse candidates whose title or tags indicate people, portraits, or brand logos."""
    title = str(item.get("title") or "").lower()
    raw_tags = item.get("tags") or []
    tag_text = " ".join(str(t.get("name", t) if isinstance(t, dict) else t).lower() for t in raw_tags)
    words = set(re.findall(r"[a-z]+", f"{title} {tag_text}"))
    return bool(words & _PEOPLE_LOGO_BLOCKLIST)


def _image_has_face(img_path: Path) -> bool:
    """Detect whether a downloaded image contains a human face using OpenCV Haar cascades."""
    try:
        import cv2

        cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        if not cascade_path.is_file():
            return False
        img = cv2.imread(str(img_path))
        if img is None:
            return False
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        detector = cv2.CascadeClassifier(str(cascade_path))
        faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
        return len(faces) > 0
    except Exception as exc:
        logger.debug("Face check skipped for %s: %s", img_path.name, exc)
        return False

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "about", "asked",
    "said", "told", "when", "then", "they", "them", "their", "there", "have", "has",
    "had", "was", "were", "are", "but", "not", "you", "your", "his", "her", "she",
    "him", "who", "what", "why", "how", "dont", "don't", "judge", "books", "cover",
    "one", "day", "man", "woman", "friend", "friends", "same", "just", "even",
    "revealed", "assumed", "identity", "looked", "saw", "next", "right", "away",
    "true", "often", "only", "more", "most", "very", "much", "many", "some",
    "walked", "returned", "wearing", "carrying", "asking", "took", "look",
    "laughed", "rudely", "rejected", "yesterday", "future", "stories", "story",
    "never", "person", "people", "worth", "always", "follow", "could", "would",
}

CONCRETE_VISUAL_TERMS: dict[str, str] = {
    "bank": "bank building counter",
    "officer": "banker office desk",
    "employee": "office worker desk",
    "loan": "loan contract signature",
    "millionaire": "gold coins wealth",
    "suit": "luxury tailored suit",
    "clothes": "simple casual clothes",
    "faded": "old worn clothes",
    "shoes": "old worn shoes",
    "phone": "mobile phone hand",
    "keypad": "classic mobile phone",
    "smartphone": "modern smartphone",
    "village": "rural village street",
    "wealth": "gold coins wealth",
    "money": "indian rupee coins",
    "cash": "indian rupee notes",
    "bonus": "gold coins desk",
    "company": "modern office building",
    "startup": "laptop notebook desk",
    "business": "modern office desk",
    "shopping": "shopping bags retail",
    "crore": "indian rupee wealth",
    "savings": "savings jar coins",
    "car": "luxury sedan car",
    "tea": "masala chai cup",
    "coffee": "coffee cup desk",
    "shop": "local retail shop",
    "house": "modern home house",
    "lifestyle": "luxury shopping bags",
    "appearance": "luxury watch desk",
    "investor": "stock market chart laptop",
    "chart": "financial growth chart",
    "gold": "gold bullion coins",
    "inflation": "grocery prices shopping cart",
    "interest": "piggy bank coins savings",
    "investing": "stock market chart laptop",
    "investment": "financial growth coins",
    "deposited": "bank deposit cash",
    "rupees": "indian rupee currency",
    "lakh": "currency notes bundle",
    "safe": "bank vault safe",
    "secure": "padlock security vault",
    "thieves": "security lock vault",
    "time": "hourglass clock desk",
    "passage": "clock time passing",
    "wisdom": "reading finance book",
    "journey": "road path sunrise",
    "purchasing": "shopping market groceries",
    "wallet": "leather wallet cash",
    "budget": "calculator notebook budget",
    "profit": "upward financial chart",
    "tax": "tax calculator documents",
    "retire": "retirement savings planning",
}

NOISE_WORDS = {
    "festival", "concert", "canyon", "nps", "hunger", "strike", "calendar",
    "mathrubhumi", "card punch", "birthday", "selfie", "meme", "screenshot",
    "comic", "cartoon", "anime", "graffiti", "doodle", "whiteboard",
    "planning graphic", "sketch", "drawing", "illustration", "postcard",
    "marathon", "10km", "5km", "runner", "flower show", "chelsea", "sit in",
    "coding", "flint",
}


def build_image_query_from_sentence(english_text: str, caption: str = "") -> str:
    """Extract a concrete visual search query from a narration sentence (avoid abstract narrative words)."""
    words = re.findall(r"[a-zA-Z]{3,}", f"{english_text} {caption}".lower())
    for w in words:
        if w in CONCRETE_VISUAL_TERMS:
            return CONCRETE_VISUAL_TERMS[w]
    return "financial planning notebook"


def build_image_queries_for_sentence(
    english_text: str,
    caption: str = "",
    count: int = 3,
) -> list[str]:
    """Build up to `count` distinct concrete visual queries from a sentence for bulk reel imagery."""
    words = re.findall(r"[a-zA-Z]{3,}", f"{english_text} {caption}".lower())
    queries: list[str] = []
    for w in words:
        q = CONCRETE_VISUAL_TERMS.get(w)
        if q and q not in queries:
            queries.append(q)
        if len(queries) >= count:
            return queries[:count]

    primary = build_image_query_from_sentence(english_text, caption)
    if primary not in queries:
        queries.append(primary)
    fallbacks = ["personal finance planning", "wealth management office", "modern business growth"]
    for fb in fallbacks:
        if len(queries) >= count:
            break
        if fb not in queries:
            queries.append(fb)
    return queries[:count]


def _score_openverse_item(item: dict, query_terms: set[str]) -> int:
    """Score Openverse candidate for title/tag relevance and reject unrelated noise."""
    title = str(item.get("title") or "").lower()
    tags_raw = item.get("tags") or []
    tag_str = " ".join(str(t.get("name", "") if isinstance(t, dict) else t) for t in tags_raw).lower()
    haystack = f"{title} {tag_str}"
    if any(nw in haystack and nw not in query_terms for nw in NOISE_WORDS):
        return -100
    score = sum(3 for term in query_terms if term in title)
    score += sum(1 for term in query_terms if term in tag_str)
    return score


def fetch_online_image_batch(
    query: str,
    slug_prefix: str,
    count: int = 3,
    cache_dir: Path | str = "caches/online_images",
    exclude_urls: set[str] | None = None,
) -> list[tuple[Path, Path]]:
    """Search Openverse for up to `count` CC0/CC-BY/PDM photos matching `query`."""
    safe_prefix = re.sub(r"[^a-zA-Z0-9_-]", "_", slug_prefix)[:40] or "scene"
    out_dir = Path(cache_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    blocked = exclude_urls if exclude_urls is not None else set()

    cached: list[tuple[Path, Path]] = []
    for idx in range(1, count + 1):
        img_p = out_dir / f"{safe_prefix}_{idx}.jpg"
        meta_p = out_dir / f"{safe_prefix}_{idx}.license.json"
        if img_p.is_file() and meta_p.is_file() and img_p.stat().st_size > 2000:
            try:
                m = json.loads(meta_p.read_text(encoding="utf-8"))
                page_u = str(m.get("page_url") or "")
                if page_u and page_u in blocked:
                    continue
                if page_u:
                    blocked.add(page_u)
            except Exception as exc:
                logger.warning("Failed reading cached Openverse meta %s: %s", meta_p.name, exc)
            cached.append((img_p, meta_p))
    if len(cached) >= count:
        return cached[:count]

    query_terms = {w.lower() for w in re.findall(r"[a-zA-Z]{3,}", query)}
    params = {
        "q": query,
        "license_type": "commercial",
        "category": "photograph",
        "page_size": max(15, count * 6),
    }
    headers = {"User-Agent": USER_AGENT}
    saved: list[tuple[Path, Path]] = list(cached)
    seen_urls: set[str] = set(blocked)
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers) as client:
            resp = client.get(OPENVERSE_API, params=params)
            if resp.status_code != 200:
                return saved
            results = resp.json().get("results") or []
            ranked = sorted(
                results,
                key=lambda it: _score_openverse_item(it, query_terms),
                reverse=True,
            )
            for item in ranked:
                if len(saved) >= count:
                    break
                if _score_openverse_item(item, query_terms) < 0:
                    continue
                lic = str(item.get("license", "")).lower()
                if lic not in ALLOWED_LICENSES:
                    continue
                if _has_people_or_logo_metadata(item):
                    continue
                w = int(item.get("width") or 0)
                h = int(item.get("height") or 0)
                if w < 640 or h < 400:
                    continue
                dl_url = str(item.get("url") or item.get("thumbnail") or "")
                page_url = str(item.get("foreign_landing_url") or dl_url)
                if not dl_url or dl_url in seen_urls or page_url in seen_urls:
                    continue
                seen_urls.add(dl_url)
                seen_urls.add(page_url)
                img_resp = client.get(dl_url)
                if img_resp.status_code != 200 or len(img_resp.content) < 2000:
                    continue
                ctype = img_resp.headers.get("content-type", "").lower()
                if "image" not in ctype and not dl_url.lower().endswith((".jpg", ".jpeg", ".png")):
                    continue
                slot = len(saved) + 1
                img_path = out_dir / f"{safe_prefix}_{slot}.jpg"
                meta_path = out_dir / f"{safe_prefix}_{slot}.license.json"
                img_path.write_bytes(img_resp.content)
                if _image_has_face(img_path):
                    img_path.unlink(missing_ok=True)
                    continue
                creator = str(item.get("creator") or "Openverse Contributor").strip()
                meta = {
                    "provider": "Openverse",
                    "title": str(item.get("title") or query),
                    "page_url": page_url,
                    "license": lic.upper(),
                    "attribution": f"\"{item.get('title', query)}\" by {creator} ({lic.upper()}) via Openverse",
                    "query": query,
                    "width": w,
                    "height": h,
                }
                meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
                saved.append((img_path, meta_path))
    except Exception as exc:
        logger.warning("Openverse batch fetch failed for query '%s': %s", query, exc)
        return saved
    return saved


def fetch_online_scene_image(
    query: str,
    slug: str,
    cache_dir: Path | str = "caches/online_images",
) -> tuple[Path, Path] | None:
    """Search Openverse for a single CC0/CC-BY/PDM photo matching `query`, download and cache locally."""
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", slug)[:48] or "scene"
    out_dir = Path(cache_dir)
    img_path = out_dir / f"{safe_slug}.jpg"
    meta_path = out_dir / f"{safe_slug}.license.json"
    if img_path.is_file() and meta_path.is_file() and img_path.stat().st_size > 2000:
        return img_path, meta_path
    batch = fetch_online_image_batch(query, safe_slug, count=1, cache_dir=out_dir)
    if batch:
        return batch[0]
    return None
