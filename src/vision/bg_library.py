"""Local background library (assets/backgrounds/) and offline rubric selector (zero render-time API calls)."""

from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx
import numpy as np
from PIL import Image, ImageDraw

from src.vision.pixabay import PixabayCandidate

BG_THEMES: tuple[str, ...] = (
    "rupee notes and coins",
    "city skyline",
    "bank building",
    "calendar or planner",
    "piggy bank or savings jar",
    "gold",
    "stock market",
    "abstract dark lights",
    "smartphone gadgets",
    "luxury car",
    "shopping restaurant",
    "coffee tea cup",
    "laptop desk",
    "house home",
    "credit card",
    "office workspace",
    "family savings",
    "education books",
)

REQUIRED_LICENSE_FIELDS: tuple[str, ...] = (
    "provider",
    "image_id",
    "page_url",
    "photographer",
    "license_name",
    "downloaded_on",
    "sha256",
    "width",
    "height",
    "theme_tags",
)


@dataclass(frozen=True)
class BackgroundLibraryEntry:
    image_path: Path
    license_path: Path
    provider: str
    image_id: str
    page_url: str
    photographer: str
    license_name: str
    downloaded_on: str
    sha256: str
    width: int
    height: int
    theme_tags: list[str]


@dataclass(frozen=True)
class ScoredLibraryBackground:
    entry: BackgroundLibraryEntry
    score: float
    breakdown: dict[str, float]


def _rebuild_index(lib_dir: Path) -> Path:
    entries = load_background_library(lib_dir)
    index_path = lib_dir / "index.json"
    payload = [
        {
            "file": e.image_path.name,
            "license_file": e.license_path.name,
            "provider": e.provider,
            "image_id": e.image_id,
            "page_url": e.page_url,
            "photographer": e.photographer,
            "license_name": e.license_name,
            "downloaded_on": e.downloaded_on,
            "sha256": e.sha256,
            "width": e.width,
            "height": e.height,
            "theme_tags": e.theme_tags,
        }
        for e in entries
    ]
    index_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return index_path


def save_to_background_library(
    candidate: PixabayCandidate,
    theme_tag: str,
    library_dir: Path | str = "assets/backgrounds",
) -> tuple[Path, Path]:
    """Download a user-selected Pixabay candidate into assets/backgrounds/ with full license.json.

    Rejects images smaller than 1080 px wide.
    """
    lib_dir = Path(library_dir)
    lib_dir.mkdir(parents=True, exist_ok=True)

    with httpx.Client(timeout=30.0, follow_redirects=True) as client:
        resp = client.get(candidate.large_image_url)
        resp.raise_for_status()
        img_bytes = resp.content

    with Image.open(io.BytesIO(img_bytes)) as im:
        actual_w, actual_h = im.size

    if actual_w < 1080:
        raise ValueError(
            f"Rejected Pixabay {candidate.id}: downloaded width {actual_w}px < 1080px minimum "
            f"(actual {actual_w}x{actual_h})."
        )

    sha256 = hashlib.sha256(img_bytes).hexdigest()
    stem = f"pixabay_{candidate.id}"
    img_path = lib_dir / f"{stem}.jpg"
    lic_path = lib_dir / f"{stem}.license.json"

    img_path.write_bytes(img_bytes)
    tags = sorted({theme_tag.strip(), *(t.strip() for t in candidate.tags.split(",") if t.strip())})
    license_meta = {
        "provider": "Pixabay",
        "image_id": str(candidate.id),
        "page_url": candidate.page_url,
        "photographer": candidate.user,
        "license_name": "Pixabay Content License (free for commercial use; attribution appreciated)",
        "downloaded_on": date.today().isoformat(),
        "sha256": sha256,
        "width": actual_w,
        "height": actual_h,
        "theme_tags": tags,
    }
    lic_path.write_text(json.dumps(license_meta, indent=2), encoding="utf-8")
    _rebuild_index(lib_dir)
    return img_path, lic_path


def load_background_library(
    library_dir: Path | str = "assets/backgrounds",
) -> list[BackgroundLibraryEntry]:
    """Load validated library images (rejects any without full license.json or <1080px wide)."""
    lib_dir = Path(library_dir)
    if not lib_dir.is_dir():
        return []

    entries: list[BackgroundLibraryEntry] = []
    for img_path in sorted(lib_dir.iterdir()):
        if img_path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            continue
        lic_path = img_path.with_suffix(".license.json")
        if not lic_path.is_file():
            continue
        try:
            meta = json.loads(lic_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if any(field not in meta or meta[field] in ("", None, []) for field in REQUIRED_LICENSE_FIELDS):
            continue
        with Image.open(img_path) as im:
            w, h = im.size
        if w < 1080:
            continue
        entries.append(
            BackgroundLibraryEntry(
                image_path=img_path,
                license_path=lic_path,
                provider=str(meta["provider"]),
                image_id=str(meta["image_id"]),
                page_url=str(meta["page_url"]),
                photographer=str(meta["photographer"]),
                license_name=str(meta["license_name"]),
                downloaded_on=str(meta["downloaded_on"]),
                sha256=str(meta["sha256"]),
                width=w,
                height=h,
                theme_tags=[str(t) for t in meta["theme_tags"]],
            )
        )
    return entries


def score_library_background(entry: BackgroundLibraryEntry, idea: str) -> ScoredLibraryBackground:
    """Score 0-100: theme relevance 35, clear space 25, dark/low contrast 20, palette 10, res/sharp 10."""
    idea_terms = {w.lower() for w in re.findall(r"[a-zA-Z]{3,}", idea)}
    tag_text = " ".join(entry.theme_tags).lower()
    hits = sum(1 for t in idea_terms if t in tag_text)
    relevance = min(35.0, 14.0 + hits * 7.0)

    with Image.open(entry.image_path) as im:
        rgb = np.asarray(im.convert("RGB").resize((360, 480)), dtype=np.float32)

    h_img = rgb.shape[0]
    gray = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

    bottom = gray[int(h_img * 0.45) :, :]
    gx = float(np.abs(np.diff(bottom, axis=1)).mean())
    clear_space = max(0.0, min(25.0, 25.0 - gx * 0.65))

    mean_luma = float(gray.mean())
    std_luma = float(gray.std())
    dark_low_contrast = max(0.0, min(12.0, (165.0 - mean_luma) / 10.0)) + max(
        0.0, min(8.0, (75.0 - std_luma) / 6.0)
    )

    sat = float((rgb.max(axis=2) - rgb.min(axis=2)).mean())
    palette = max(0.0, min(10.0, 10.0 - max(0.0, sat - 65.0) * 0.12))

    res_pts = 5.0 if (entry.width >= 1080 and entry.height >= 1080) else 2.5
    lap_approx = float(np.abs(np.diff(gray, n=2, axis=0)).mean())
    res_sharp = res_pts + min(5.0, lap_approx * 0.45)

    total = round(relevance + clear_space + dark_low_contrast + palette + res_sharp, 1)
    return ScoredLibraryBackground(
        entry=entry,
        score=total,
        breakdown={
            "relevance": round(relevance, 1),
            "clear_space": round(clear_space, 1),
            "dark_low_contrast": round(dark_low_contrast, 1),
            "palette": round(palette, 1),
            "res_sharp": round(res_sharp, 1),
        },
    )


def save_library_contact_sheet(
    top_3: list[ScoredLibraryBackground],
    out_path: Path | str,
) -> Path:
    """Save contact sheet of top 3 local library candidates to qa_backgrounds/."""
    items = top_3[:3]
    tile_w, tile_h = 300, 420
    sheet = Image.new("RGB", (tile_w * max(1, len(items)), tile_h + 72), (20, 21, 27))
    draw = ImageDraw.Draw(sheet)
    for idx, sb in enumerate(items):
        with Image.open(sb.entry.image_path) as im:
            thumb = im.convert("RGB").resize((tile_w - 16, tile_h - 16))
        sheet.paste(thumb, (idx * tile_w + 8, 8))
        draw.text(
            (idx * tile_w + 12, tile_h + 10),
            f"#{idx + 1} ID:{sb.entry.image_id} ({sb.score}/100)",
            fill=(247, 245, 240),
        )
        draw.text(
            (idx * tile_w + 12, tile_h + 32),
            f"{sb.entry.width}x{sb.entry.height} | {sb.entry.photographer}",
            fill=(190, 194, 204),
        )
    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_p)
    return out_p


def select_background_from_library(
    idea: str,
    library_dir: Path | str = "assets/backgrounds",
    qa_dir: Path | str = "outputs/sip_vs_rd/qa_backgrounds",
    history_path: Path | str = "caches/bg_history.json",
) -> tuple[ScoredLibraryBackground, list[ScoredLibraryBackground], Path]:
    """Pick the top-scoring local background (no API calls, no repeat in last 10 videos)."""
    entries = load_background_library(library_dir)
    if not entries:
        raise ValueError(f"Background library at '{library_dir}' is empty or has no valid >=1080px entries.")

    hist_p = Path(history_path)
    history: list[str] = []
    if hist_p.is_file():
        try:
            history = [str(x) for x in json.loads(hist_p.read_text(encoding="utf-8"))]
        except (json.JSONDecodeError, OSError):
            history = []

    recent = set(history[-10:])
    pool = [e for e in entries if e.image_id not in recent] or entries
    scored = sorted((score_library_background(e, idea) for e in pool), key=lambda s: s.score, reverse=True)
    top_3 = scored[:3]
    contact_path = save_library_contact_sheet(top_3, Path(qa_dir) / "contact_sheet.png")

    winner = top_3[0]
    hist_p.parent.mkdir(parents=True, exist_ok=True)
    hist_p.write_text(json.dumps((history + [winner.entry.image_id])[-20:], indent=2), encoding="utf-8")
    return winner, top_3, contact_path
