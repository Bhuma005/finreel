"""Licensed music and SFX library loader (strictly requires complete license.json)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}
REQUIRED_LICENSE_FIELDS = (
    "title",
    "artist",
    "source_url",
    "license_name",
    "license_url",
    "attribution_required",
    "attribution_text",
    "platforms_allowed",
    "downloaded_on",
    "bpm",
    "mood",
)


class LicenseValidationError(ValueError):
    """Raised when an audio asset lacks a complete or platform-confirmed license.json."""


@dataclass(frozen=True)
class LicensedTrack:
    """Validated music or SFX asset with license metadata."""

    audio_path: Path
    license_path: Path
    title: str
    artist: str
    source_url: str
    license_name: str
    license_url: str
    attribution_required: bool
    attribution_text: str
    platforms_allowed: list[str]
    downloaded_on: str
    bpm: float
    mood: str


def _parse_license_json(audio_path: Path) -> LicensedTrack:
    lic_path = audio_path.with_suffix(".license.json")
    if not lic_path.is_file():
        alt = audio_path.parent / "license.json"
        if alt.is_file() and len([p for p in audio_path.parent.iterdir() if p.suffix.lower() in AUDIO_EXTENSIONS]) == 1:
            lic_path = alt
        else:
            raise LicenseValidationError(f"Missing license.json for audio asset: {audio_path}")

    data: dict[str, Any] = json.loads(lic_path.read_text(encoding="utf-8"))
    missing = [k for k in REQUIRED_LICENSE_FIELDS if k not in data]
    if missing:
        raise LicenseValidationError(f"Incomplete {lic_path}: missing fields {missing}")

    platforms = data["platforms_allowed"]
    if isinstance(platforms, str):
        platforms = [platforms]
    platforms_norm = [str(p).strip().lower() for p in platforms]
    if not platforms_norm or "unknown" in platforms_norm:
        raise LicenseValidationError(
            f"Asset '{audio_path.name}' has platforms_allowed={platforms}; user confirmation required for YouTube/Instagram."
        )

    return LicensedTrack(
        audio_path=audio_path,
        license_path=lic_path,
        title=str(data["title"]),
        artist=str(data["artist"]),
        source_url=str(data["source_url"]),
        license_name=str(data["license_name"]),
        license_url=str(data["license_url"]),
        attribution_required=bool(data["attribution_required"]),
        attribution_text=str(data["attribution_text"]),
        platforms_allowed=platforms_norm,
        downloaded_on=str(data["downloaded_on"]),
        bpm=float(data["bpm"]),
        mood=str(data["mood"]),
    )


def load_licensed_library(folder: Path | str) -> tuple[list[LicensedTrack], list[str]]:
    """Load all valid licensed tracks from `folder`, returning (valid_tracks, warnings)."""
    root = Path(folder)
    if not root.is_dir():
        return [], []

    valid: list[LicensedTrack] = []
    warnings: list[str] = []
    for item in sorted(root.iterdir()):
        if item.is_file() and item.suffix.lower() in AUDIO_EXTENSIONS:
            try:
                valid.append(_parse_license_json(item))
            except (LicenseValidationError, ValueError, TypeError, OSError) as exc:
                warnings.append(str(exc))
    return valid, warnings


def select_music_track(
    tracks: list[LicensedTrack],
    *,
    preferred_bpm: tuple[float, float] = (90.0, 100.0),
    mood: str | None = None,
) -> LicensedTrack | None:
    """Select the best licensed music track matching mood and BPM."""
    if not tracks:
        return None
    pool = tracks
    if mood:
        mood_matches = [t for t in tracks if mood.lower() in t.mood.lower()]
        if mood_matches:
            pool = mood_matches
    mid_bpm = (preferred_bpm[0] + preferred_bpm[1]) / 2.0
    return min(pool, key=lambda t: abs(t.bpm - mid_bpm))


def format_attribution_block(tracks: list[LicensedTrack]) -> str:
    """Format metadata.txt attribution lines and license evidence for used tracks."""
    if not tracks:
        return ""
    lines: list[str] = []
    for t in tracks:
        if t.attribution_required and t.attribution_text.strip():
            lines.append(f"Music/SFX Credit: {t.attribution_text.strip()}")
        lines.append(f"License Evidence: {t.title} ({t.license_name}) | {t.source_url} | downloaded {t.downloaded_on}")
    return "\n".join(lines)
