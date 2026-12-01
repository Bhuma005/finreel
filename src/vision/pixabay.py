"""Human-in-the-loop Pixabay API search client (24-hour cached, never auto-picks)."""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx


PIXABAY_API_URL = "https://pixabay.com/api/"
CACHE_TTL_SECONDS = 86400


@dataclass(frozen=True)
class PixabayCandidate:
    id: int
    page_url: str
    preview_url: str
    large_image_url: str
    width: int
    height: int
    tags: str
    user: str
    user_id: int

    @property
    def credit(self) -> str:
        return f"Image by {self.user} on Pixabay"


def _slugify(text: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in text.lower()).strip("_")[:48] or "query"


def search_pixabay_photos(
    query: str,
    per_page: int = 5,
    orientation: str = "all",
    cache_dir: Path | str = "caches/pixabay",
    api_key: str | None = None,
    cache_ttl_seconds: int = CACHE_TTL_SECONDS,
) -> list[PixabayCandidate]:
    """Search Pixabay photos (max 5 results) with 24-hour response caching.

    Human-in-the-loop only: callers must present these candidates with Pixabay credit
    and page_url and wait for explicit user selection before calling download_pixabay_choice.
    """
    limit = max(3, min(int(per_page), 5))
    cache_root = Path(cache_dir)
    cache_root.mkdir(parents=True, exist_ok=True)
    cache_path = cache_root / f"{_slugify(query)}_{orientation}_{limit}.json"

    payload: dict | None = None
    if cache_path.is_file():
        age = time.time() - cache_path.stat().st_mtime
        if age <= cache_ttl_seconds:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))

    if payload is None:
        key = (api_key or os.environ.get("PIXABAY_API_KEY", "")).strip()
        if not key:
            raise ValueError("PIXABAY_API_KEY is not set.")
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(
                PIXABAY_API_URL,
                params={
                    "key": key,
                    "q": query,
                    "image_type": "photo",
                    "orientation": orientation,
                    "safesearch": "true",
                    "per_page": limit,
                },
            )
            resp.raise_for_status()
            payload = resp.json()
        cache_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    hits = payload.get("hits", [])[:limit]
    return [
        PixabayCandidate(
            id=int(h["id"]),
            page_url=str(h["pageURL"]),
            preview_url=str(h.get("webformatURL") or h.get("previewURL", "")),
            large_image_url=str(h.get("largeImageURL") or h.get("webformatURL", "")),
            width=int(h.get("imageWidth", 0)),
            height=int(h.get("imageHeight", 0)),
            tags=str(h.get("tags", "")),
            user=str(h.get("user", "Unknown")),
            user_id=int(h.get("user_id", 0)),
        )
        for h in hits
    ]


def download_pixabay_choice(
    candidate: PixabayCandidate,
    dest_dir: Path | str,
    filename: str = "bg_photo.jpg",
) -> tuple[Path, Path]:
    """Download a user-selected Pixabay candidate and write its attribution .license.json."""
    out_dir = Path(dest_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    img_path = out_dir / filename
    meta_path = img_path.with_suffix(".license.json")

    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        resp = client.get(candidate.large_image_url)
        resp.raise_for_status()
        img_path.write_bytes(resp.content)

    license_meta = {
        "source": "Pixabay API",
        "license": "Pixabay Content License (free for commercial use; attribution appreciated)",
        "attribution": candidate.credit,
        "page_url": candidate.page_url,
        "pixabay_id": candidate.id,
        "tags": candidate.tags,
        "width": candidate.width,
        "height": candidate.height,
        "candidate": asdict(candidate),
    }
    meta_path.write_text(json.dumps(license_meta, indent=2), encoding="utf-8")
    return img_path, meta_path
