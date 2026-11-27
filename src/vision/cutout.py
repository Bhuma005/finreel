"""Photo validation and CPU background removal via rembg."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

MIN_WIDTH = 480
MIN_HEIGHT = 480
MIN_SUBJECT_COVERAGE = 0.08
MAX_SUBJECT_COVERAGE = 0.92


@dataclass(frozen=True)
class PhotoInfo:
    """Validated metadata for an input portrait photo."""

    path: Path
    width: int
    height: int
    mode: str


def validate_photo(
    photo_path: Path | str,
    min_width: int = MIN_WIDTH,
    min_height: int = MIN_HEIGHT,
) -> PhotoInfo:
    """Validate that a photo exists, is readable, and meets minimum dimensions."""
    path = Path(photo_path)
    if not path.is_file():
        raise FileNotFoundError(f"Photo not found: {path}")

    with Image.open(path) as img:
        img.load()
        width, height = img.size
        mode = img.mode

    if width < min_width or height < min_height:
        raise ValueError(
            f"Photo too small ({width}x{height}). Minimum required is {min_width}x{min_height}."
        )

    return PhotoInfo(path=path, width=width, height=height, mode=mode)


def validate_cutout_subject(rgba_image: Image.Image) -> float:
    """Verify the cutout has one clear subject (non-empty, non-full-frame, single dominant mass)."""
    if rgba_image.mode != "RGBA":
        raise ValueError(f"Expected RGBA cutout image, got {rgba_image.mode}")

    alpha = np.asarray(rgba_image.getchannel("A"), dtype=np.uint8)
    foreground_mask = alpha > 127
    coverage = float(np.mean(foreground_mask))

    if coverage < MIN_SUBJECT_COVERAGE:
        raise ValueError(
            f"No clear subject detected (foreground coverage {coverage:.1%} < {MIN_SUBJECT_COVERAGE:.0%})."
        )
    if coverage > MAX_SUBJECT_COVERAGE:
        raise ValueError(
            f"Background removal failed to isolate subject (coverage {coverage:.1%} > {MAX_SUBJECT_COVERAGE:.0%})."
        )

    # Check that foreground pixels are not scattered noise: bounding box should hold substantial density
    ys, xs = np.where(foreground_mask)
    bbox_area = max(1, (int(ys.max()) - int(ys.min()) + 1) * (int(xs.max()) - int(xs.min()) + 1))
    fill_ratio = float(foreground_mask.sum()) / float(bbox_area)
    if fill_ratio < 0.20:
        raise ValueError(
            f"Subject appears fragmented (bounding-box fill ratio {fill_ratio:.2f} < 0.20)."
        )

    return coverage


def _decontaminate_green_fringe(rgba_image: Image.Image) -> Image.Image:
    """Suppress green/colored background spill on semi-transparent cutout edges."""
    arr = np.asarray(rgba_image, dtype=np.uint8).copy()
    alpha = arr[:, :, 3]
    # Target semi-transparent edge pixels and a 1px border around transparency
    edge_mask = (alpha > 0) & (alpha < 245)
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)

    green_spill = edge_mask & (g > r) & (g > b)
    arr[green_spill, 1] = np.clip(np.maximum(r[green_spill], b[green_spill]) + 4, 0, 255).astype(
        np.uint8
    )
    # Tighten faint wispy alpha fringe (< 32)
    arr[alpha < 32, 3] = 0
    return Image.fromarray(arr, mode="RGBA")


def create_cutout(
    input_path: Path | str,
    output_path: Path | str,
    model_name: str = "u2net_human_seg",
) -> tuple[Path, float]:
    """Validate photo, remove background on CPU with rembg, clean edge halos, and save RGBA PNG."""
    info = validate_photo(input_path)

    from rembg import new_session, remove

    with Image.open(info.path) as src:
        rgb = src.convert("RGB")
        session = new_session(model_name, providers=["CPUExecutionProvider"])
        cutout = remove(
            rgb,
            session=session,
            alpha_matting=True,
            alpha_matting_foreground_threshold=240,
            alpha_matting_background_threshold=15,
            alpha_matting_erode_size=6,
        )

    if not isinstance(cutout, Image.Image):
        cutout = Image.fromarray(cutout)
    cutout = _decontaminate_green_fringe(cutout.convert("RGBA"))

    coverage = validate_cutout_subject(cutout)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    cutout.save(out, format="PNG")
    return out, coverage
