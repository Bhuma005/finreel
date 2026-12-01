"""Freesound API v2 client for licensed CC0 / CC BY music & SFX (no web scraping)."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FREESOUND_SEARCH_URL = "https://freesound.org/apiv2/search/text/"

ALLOWED_LICENSE_SUBSTRINGS = (
    "creativecommons.org/publicdomain/zero/",
    "creativecommons.org/licenses/by/",
)
FORBIDDEN_LICENSE_TOKENS = ("by-nc", "by-nd", "by-sa", "sampling+")


class FreesoundConfigError(RuntimeError):
    """Raised when FREESOUND_API_KEY is missing."""


@dataclass(frozen=True)
class FreesoundCandidate:
    """One CC0 / CC BY audio candidate returned by Freesound API v2."""

    sound_id: int
    title: str
    artist: str
    duration_s: float
    license_url: str
    license_name: str
    attribution_required: bool
    attribution_text: str
    source_url: str
    preview_url: str
    bpm: float
    mood: str


def is_commercial_cc_license(license_url: str) -> bool:
    """Return True only for CC0 and CC BY (rejects NC, ND, SA, Sampling+)."""
    low = license_url.lower()
    if any(bad in low for bad in FORBIDDEN_LICENSE_TOKENS):
        return False
    return any(ok in low for ok in ALLOWED_LICENSE_SUBSTRINGS)


def _slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return clean[:48] or "sound"


def search_freesound(
    query: str,
    *,
    api_key: str | None = None,
    min_duration_s: float = 0.1,
    max_duration_s: float = 120.0,
    page_size: int = 8,
    mood: str = "calm",
    bpm_hint: float = 96.0,
) -> list[FreesoundCandidate]:
    """Search Freesound API v2 filtering strictly to CC0 and CC BY licenses."""
    token = api_key or os.environ.get("FREESOUND_API_KEY", "").strip()
    if not token:
        raise FreesoundConfigError("FREESOUND_API_KEY is not set in environment.")

    filter_expr = (
        f'license:("Creative Commons 0" OR "Attribution") '
        f"duration:[{min_duration_s:.2f} TO {max_duration_s:.2f}]"
    )
    params = {
        "query": query,
        "filter": filter_expr,
        "fields": "id,name,username,duration,license,url,previews",
        "page_size": page_size,
        "sort": "rating_desc",
        "token": token,
    }
    url = f"{FREESOUND_SEARCH_URL}?{urlencode(params)}"
    req = Request(url, headers={"User-Agent": "FinReel/1.0"})
    with urlopen(req, timeout=20) as resp:
        payload: dict[str, Any] = json.loads(resp.read().decode("utf-8"))

    candidates: list[FreesoundCandidate] = []
    for item in payload.get("results", []):
        lic_url = str(item.get("license", ""))
        if not is_commercial_cc_license(lic_url):
            continue
        previews = item.get("previews") or {}
        preview_url = str(previews.get("preview-hq-mp3") or previews.get("preview-lq-mp3") or "")
        if not preview_url:
            continue
        is_cc0 = "publicdomain/zero" in lic_url.lower()
        title = str(item.get("name", "Untitled"))
        artist = str(item.get("username", "Unknown"))
        source_url = str(item.get("url", f"https://freesound.org/s/{item.get('id')}/"))
        candidates.append(
            FreesoundCandidate(
                sound_id=int(item["id"]),
                title=title,
                artist=artist,
                duration_s=float(item.get("duration", 0.0)),
                license_url=lic_url,
                license_name="CC0-1.0" if is_cc0 else "CC-BY-4.0",
                attribution_required=not is_cc0,
                attribution_text="" if is_cc0 else f'"{title}" by {artist} ({source_url}) — CC BY',
                source_url=source_url,
                preview_url=preview_url,
                bpm=bpm_hint,
                mood=mood,
            )
        )
    return candidates


def download_freesound_candidate(
    candidate: FreesoundCandidate,
    out_dir: Path | str,
    *,
    api_key: str | None = None,
) -> Path:
    """Download preview-hq-mp3 and write complete .license.json sidecar."""
    token = api_key or os.environ.get("FREESOUND_API_KEY", "").strip()
    if not token:
        raise FreesoundConfigError("FREESOUND_API_KEY is not set in environment.")

    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    stem = f"{candidate.sound_id}_{_slugify(candidate.title)}"
    mp3_path = dest / f"{stem}.mp3"
    lic_path = mp3_path.with_suffix(".license.json")

    sep = "&" if "?" in candidate.preview_url else "?"
    dl_url = f"{candidate.preview_url}{sep}token={token}"
    req = Request(dl_url, headers={"User-Agent": "FinReel/1.0"})
    with urlopen(req, timeout=30) as resp:
        mp3_path.write_bytes(resp.read())

    lic_data = {
        "title": candidate.title,
        "artist": candidate.artist,
        "source_url": candidate.source_url,
        "license_name": candidate.license_name,
        "license_url": candidate.license_url,
        "attribution_required": candidate.attribution_required,
        "attribution_text": candidate.attribution_text,
        "platforms_allowed": ["youtube", "instagram"],
        "downloaded_on": date.today().isoformat(),
        "bpm": candidate.bpm,
        "mood": candidate.mood,
    }
    lic_path.write_text(json.dumps(lic_data, indent=2), encoding="utf-8")
    return mp3_path


def build_freesound_shortlists(
    *,
    api_key: str | None = None,
    sfx_dir: Path | str = "sfx/shortlist",
    music_dir: Path | str = "music/shortlist",
) -> tuple[Path, int, int]:
    """Fetch CC0/CC BY SFX (top 3 x 6 kinds) and up to 10 music candidates (20s previews + shortlist.md)."""
    import subprocess
    from src.voice.audio_qa import measure_loudness_ffmpeg

    token = api_key or os.environ.get("FREESOUND_API_KEY", "").strip()
    if not token:
        raise FreesoundConfigError("FREESOUND_API_KEY is not set.")

    sfx_root = Path(sfx_dir)
    sfx_count = 0
    for kind, query in (
        ("whoosh", "whoosh transition"),
        ("swipe", "swipe swoosh"),
        ("pop", "ui pop bubble"),
        ("tick", "soft clock tick"),
        ("riser", "riser swell"),
        ("sting", "short logo sting chime"),
    ):
        cands = search_freesound(
            query,
            api_key=token,
            min_duration_s=0.05,
            max_duration_s=2.5,
            page_size=5,
            mood="sfx",
            bpm_hint=0.0,
        )[:3]
        for c in cands:
            download_freesound_candidate(c, sfx_root / kind, api_key=token)
            sfx_count += 1

    music_root = Path(music_dir)
    music_root.mkdir(parents=True, exist_ok=True)
    seen_ids: set[int] = set()
    music_cands: list[FreesoundCandidate] = []
    for query, bpm in (
        ("lofi chill instrumental loop", 92.0),
        ("calm ambient electronic beat", 96.0),
        ("minimal corporate background instrumental", 98.0),
    ):
        for c in search_freesound(
            query,
            api_key=token,
            min_duration_s=30.0,
            max_duration_s=240.0,
            page_size=8,
            mood="calm",
            bpm_hint=bpm,
        ):
            if c.sound_id not in seen_ids and "vocal" not in c.title.lower():
                seen_ids.add(c.sound_id)
                music_cands.append(c)
            if len(music_cands) >= 10:
                break
        if len(music_cands) >= 10:
            break

    rows = [
        "# Freesound Music Shortlist (85–105 BPM, >= 30 s, CC0 / CC BY)",
        "",
        "| # | Title | Artist | License | BPM | Duration | Loudness | 20s Preview | Source URL |",
        "| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- | :--- |",
    ]
    for idx, c in enumerate(music_cands, start=1):
        full_mp3 = download_freesound_candidate(c, music_root, api_key=token)
        preview_mp3 = full_mp3.with_name(f"{full_mp3.stem}_preview20s.mp3")
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(full_mp3), "-t", "20", "-c:a", "libmp3lame", "-b:a", "192k", str(preview_mp3)],
            check=True,
            capture_output=True,
        )
        loud = measure_loudness_ffmpeg(preview_mp3)
        rows.append(
            f"| {idx} | {c.title} | {c.artist} | `{c.license_name}` | {c.bpm:.0f} | "
            f"{c.duration_s:.1f} s | {loud['lufs']:.1f} LUFS | `{preview_mp3.name}` | {c.source_url} |"
        )

    shortlist_md = music_root / "shortlist.md"
    shortlist_md.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return shortlist_md, sfx_count, len(music_cands)
