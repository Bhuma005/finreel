"""Safety helpers: photo size/blur validation, LLM limit messages, Windows wake lock, disk cleanup."""

from __future__ import annotations

import ctypes
import logging
import os
import platform
import re
import shutil
from pathlib import Path
from typing import Any

from src.vision.cutout import validate_photo

logger = logging.getLogger(__name__)
MIN_BLUR_VARIANCE = 60.0

_SECRET_ENV_VARS = (
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "PEXELS_API_KEY",
    "FREESOUND_API_KEY",
    "FINREEL_ACCESS_TOKEN",
    "FINREEL_BASIC_PASSWORD",
)


def redact_secrets(text: str) -> str:
    """Strip all *_KEY, *_TOKEN, *_SECRET env values, Bearer tokens, and ?key= params from logs/errors."""
    out = str(text or "")
    for env_name, val in os.environ.items():
        if env_name.endswith(("_KEY", "_TOKEN", "_SECRET")) or env_name in _SECRET_ENV_VARS:
            clean_val = (val or "").strip()
            if clean_val and len(clean_val) >= 6:
                out = out.replace(clean_val, "[REDACTED]")
    out = re.sub(r"([?&]key=)[^&\s\"']+", r"\1[REDACTED]", out, flags=re.IGNORECASE)
    out = re.sub(r"\b(AIza[0-9A-Za-z_-]{16,}|gsk_[0-9A-Za-z]{16,}|AQ\.[0-9A-Za-z_-]{16,})\b", "[REDACTED]", out)
    out = re.sub(r"(Bearer\s+)[A-Za-z0-9._-]+", r"\1[REDACTED]", out, flags=re.IGNORECASE)
    return out


def validate_uploaded_photo(
    photo_path: Path | str,
    min_dim: int = 480,
    min_blur_variance: float = MIN_BLUR_VARIANCE,
) -> dict[str, Any]:
    """Reject photos that are too small (<480x480) or too blurry (Laplacian variance < 60)."""
    info = validate_photo(photo_path, min_width=min_dim, min_height=min_dim)

    import cv2

    img = cv2.imread(str(info.path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError("Could not decode uploaded photo.")
    blur_var = float(cv2.Laplacian(img, cv2.CV_64F).var())
    if blur_var < min_blur_variance:
        raise ValueError(
            f"Photo is too blurry (sharpness {blur_var:.1f} < {min_blur_variance:.0f}). "
            "Please upload a sharp, well-lit photo."
        )
    return {
        "width": info.width,
        "height": info.height,
        "sharpness": round(blur_var, 1),
    }


def format_friendly_error(exc: Exception) -> str:
    """Return a clear, secret-redacted user-facing error message, highlighting LLM rate/quota limits."""
    msg = redact_secrets(str(exc))
    low = msg.lower()
    is_http_429 = bool(re.search(r"\b(http|status|code)\s*[:=]?\s*429\b", low)) or exc.__class__.__name__ == "RateLimitError"
    if is_http_429 or any(
        tok in low
        for tok in ("resourceexhausted", "resource_exhausted", "rate limit", "quota exceeded", "too many requests")
    ):
        return (
            "LLM rate/quota limit hit. Please wait 1–2 minutes and click Retry — "
            "your job will resume from the saved cache."
        )
    return msg


class KeepAwakeGuard:
    """Prevent Windows from sleeping while a render job is actively running."""

    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    ES_DISPLAY_REQUIRED = 0x00000002

    def __enter__(self) -> KeepAwakeGuard:
        if platform.system() == "Windows":
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(
                    self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED | self.ES_DISPLAY_REQUIRED
                )
            except Exception as exc:
                logger.debug("KeepAwakeGuard enter failed: %s", redact_secrets(str(exc)))
        return self

    def __exit__(self, *args: object) -> None:
        if platform.system() == "Windows":
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)
            except Exception as exc:
                logger.debug("KeepAwakeGuard exit failed: %s", redact_secrets(str(exc)))


def get_outputs_disk_usage(outputs_dir: Path | str = "outputs") -> dict[str, Any]:
    """Return total bytes, MB, and job render folder count under outputs/."""
    root = Path(outputs_dir)
    total_bytes = 0
    if root.is_dir():
        for p in root.rglob("*"):
            if p.is_file():
                try:
                    total_bytes += p.stat().st_size
                except OSError:
                    pass
    jobs_root = root / "jobs"
    job_dirs = [d for d in jobs_root.iterdir() if d.is_dir()] if jobs_root.is_dir() else []
    return {
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "job_render_count": len(job_dirs),
    }


def cleanup_old_renders(
    outputs_dir: Path | str = "outputs",
    active_job_ids: set[str] | None = None,
    keep_latest: int = 3,
) -> dict[str, Any]:
    """Delete old job render directories under outputs/jobs/, keeping active jobs and the latest N."""
    jobs_root = Path(outputs_dir) / "jobs"
    if not jobs_root.is_dir():
        return {"deleted_count": 0, "freed_mb": 0.0}

    protected = active_job_ids or set()
    dirs = sorted(
        (d for d in jobs_root.iterdir() if d.is_dir()),
        key=lambda d: d.stat().st_mtime,
        reverse=True,
    )
    deleted = 0
    freed_bytes = 0
    deleted_ids: list[str] = []
    for idx, d in enumerate(dirs):
        if idx < keep_latest or d.name in protected:
            continue
        dir_bytes = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
        shutil.rmtree(d, ignore_errors=True)
        deleted += 1
        freed_bytes += dir_bytes
        deleted_ids.append(d.name)

    return {
        "deleted_count": deleted,
        "deleted_job_ids": deleted_ids,
        "freed_mb": round(freed_bytes / (1024 * 1024), 2),
    }
