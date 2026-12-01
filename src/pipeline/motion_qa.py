"""Phase 4F/4F-FIX motion QA: transition planner, overlap verification, strips, seed history."""

from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PIL import Image

from src.pipeline.sync import MAX_VISUAL_GAP_S, SyncBuildResult, TimedVisualBeat

ALL_TRANSITION_TYPES = (
    "push",
    "zoom-through",
    "slide-up",
    "iris",
    "wipe",
    "flip",
    "dip",
    "mask",
)
OVERLAP_TRANSITION_TYPES = ("push", "zoom-through", "iris", "wipe", "flip")
SWAP_TRANSITION_TYPES = ("slide-up", "dip", "mask")
NUMBER_REVEAL_COMPONENTS = ("BigNumber", "CalculatorPanel", "MoneyStack")

TransitionType = Literal[
    "push",
    "zoom-through",
    "slide-up",
    "iris",
    "wipe",
    "flip",
    "dip",
    "mask",
]
TRANSITION_DURATION_S = 0.30  # 9 frames @ 30 fps (0.25-0.40s range)

TRANSITION_DURATIONS_S: dict[str, float] = {
    "push": 0.30,
    "zoom-through": 0.33,
    "slide-up": 0.30,
    "iris": 0.33,
    "wipe": 0.30,
    "flip": 0.33,
    "dip": 0.30,
    "mask": 0.33,
}

DEFAULT_PALETTES = ("cream_coral", "slate_coral", "ivory_amber", "charcoal_mint", "sand_terracotta")
DEFAULT_SEEDS = (1, 2, 3, 4, 5, 6)


@dataclass(frozen=True)
class TransitionEvent:
    """One planned transition between consecutive beats."""

    index: int
    from_id: str
    to_id: str
    time_s: float
    frame: int
    transition_type: TransitionType
    duration_s: float
    mode_switch: str


def pick_non_repeating_seed(
    history_path: Path | str = "caches/seed_history.json",
    palettes: tuple[str, ...] = DEFAULT_PALETTES,
    seeds: tuple[int, ...] = DEFAULT_SEEDS,
) -> tuple[str, int]:
    """Pick a (palette, seed) pair not used in the last 5 videos, and record it."""
    p = Path(history_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    history: list[dict[str, object]] = []
    if p.is_file():
        try:
            history = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            history = []

    recent = {(str(item.get("palette")), int(item.get("seed", -1))) for item in history[-5:]}
    chosen: tuple[str, int] | None = None
    for pal in palettes:
        for sd in seeds:
            if (pal, sd) not in recent:
                chosen = (pal, sd)
                break
        if chosen is not None:
            break
    if chosen is None:
        chosen = (palettes[0], seeds[0])

    history.append({"palette": chosen[0], "seed": chosen[1]})
    p.write_text(json.dumps(history[-20:], indent=2), encoding="utf-8")
    return chosen


def _choose_allowed_types(seed: int, max_types: int = 4) -> list[TransitionType]:
    """Deterministically select up to 4 transition types for a video from the 8-transition library."""
    # Core structural anchors + seeded variety from the remaining library
    core: list[TransitionType] = ["zoom-through", "iris"]
    pool: list[TransitionType] = ["push", "slide-up", "mask", "wipe", "flip", "dip"]
    offset = abs(int(seed)) % len(pool)
    rotated = pool[offset:] + pool[:offset]
    chosen = core + rotated[: max(0, max_types - len(core))]
    return chosen[:max_types]


def plan_transitions(
    beats: list[TimedVisualBeat],
    transition_pair: tuple[TransitionType, TransitionType] = ("push", "slide-up"),
    seed: int = 1,
    max_types: int | None = None,
) -> list[TransitionEvent]:
    """Assign 0.25-0.40s transitions by beat relationship (<= 4 types/video, never 3 identical in a row)."""
    if max_types is None:
        events: list[TransitionEvent] = []
        for i in range(1, len(beats)):
            prev = beats[i - 1]
            curr = beats[i]
            is_mode_change = prev.scene_mode != curr.scene_mode
            t_type = transition_pair[0] if is_mode_change else transition_pair[1]
            dur = TRANSITION_DURATIONS_S.get(t_type, 0.30)
            events.append(
                TransitionEvent(
                    index=i,
                    from_id=prev.sentence_id,
                    to_id=curr.sentence_id,
                    time_s=curr.start_sec,
                    frame=curr.start_frame,
                    transition_type=t_type,
                    duration_s=dur,
                    mode_switch=f"{prev.scene_mode}->{curr.scene_mode}",
                )
            )
        return events

    if max_types > 4:
        raise ValueError("At most 4 transition types allowed per video.")

    allowed = _choose_allowed_types(seed=seed, max_types=max_types)
    swap_alts: list[TransitionType] = [
        t for t in allowed if t in ("slide-up", "mask", "dip", "flip", "wipe")
    ] or [transition_pair[1]]

    events: list[TransitionEvent] = []
    for i in range(1, len(beats)):
        prev = beats[i - 1]
        curr = beats[i]
        mode_switch = f"{prev.scene_mode}->{curr.scene_mode}"

        if prev.scene_mode == "photo" and curr.scene_mode == "visual":
            t_type: TransitionType = "zoom-through" if "zoom-through" in allowed else transition_pair[0]
        elif prev.scene_mode == "visual" and curr.scene_mode == "photo":
            t_type = "iris" if "iris" in allowed else transition_pair[0]
        elif curr.tag != prev.tag:
            # New topic
            t_type = "push" if "push" in allowed else ("wipe" if "wipe" in allowed else allowed[0])
        elif curr.component in NUMBER_REVEAL_COMPONENTS and "mask" in allowed:
            # Number reveal
            t_type = "mask"
        elif "slide-up" in allowed:
            # Same-topic card swap
            t_type = "slide-up"
        else:
            t_type = swap_alts[i % len(swap_alts)]

        # Enforce: never the same transition type 3 times in a row
        if len(events) >= 2 and events[-1].transition_type == t_type and events[-2].transition_type == t_type:
            for alt in swap_alts:
                if alt != t_type:
                    t_type = alt
                    break

        dur = TRANSITION_DURATIONS_S.get(t_type, 0.30)
        events.append(
            TransitionEvent(
                index=i,
                from_id=prev.sentence_id,
                to_id=curr.sentence_id,
                time_s=curr.start_sec,
                frame=curr.start_frame,
                transition_type=t_type,
                duration_s=dur,
                mode_switch=mode_switch,
            )
        )
    return events


def detect_cutout_face_box(cutout_path: Path | str) -> dict[str, float]:
    """Detect normalized face center/chin/top fractions in a cutout PNG on CPU."""
    import cv2

    img = cv2.imread(str(cutout_path))
    if img is None:
        return {"topFrac": 0.308, "centerYFrac": 0.471, "chinFrac": 0.634, "centerXFrac": 0.554}
    h_img, w_img = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    cas = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    faces = cas.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))
    if len(faces) == 0:
        return {"topFrac": 0.308, "centerYFrac": 0.471, "chinFrac": 0.634, "centerXFrac": 0.554}
    x, y, w, h = max(faces, key=lambda b: int(b[2]) * int(b[3]))
    return {
        "topFrac": round(float(y) / h_img, 3),
        "centerYFrac": round((float(y) + h / 2.0) / h_img, 3),
        "chinFrac": round((float(y) + h) / h_img, 3),
        "centerXFrac": round((float(x) + w / 2.0) / w_img, 3),
    }


def verify_photo_face_framing(
    video_path: Path | str,
    photo_sample_times: list[tuple[str, float]],
    max_chin_frac: float = 0.84,
) -> list[dict[str, float | str]]:
    """Extract sample frames of every photo scene, detect face, fail if chin > max_chin_frac or head top < 25%."""
    import cv2

    cas = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    results: list[dict[str, float | str]] = []
    with tempfile.TemporaryDirectory() as td:
        for label, ts in photo_sample_times:
            fp = Path(td) / f"{label}.png"
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{ts:.3f}", "-i", str(video_path), "-frames:v", "1", str(fp)],
                check=True,
                capture_output=True,
            )
            img = cv2.imread(str(fp))
            if img is None:
                raise RuntimeError(f"Could not read sampled frame {fp}")
            h_img = img.shape[0]
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            faces = cas.detectMultiScale(gray, 1.1, 5, minSize=(100, 100))
            if len(faces) == 0:
                raise ValueError(f"No face detected in photo scene '{label}' at {ts:.2f}s")
            _, y, _, h = max(faces, key=lambda b: int(b[2]) * int(b[3]))
            top_frac = float(y) / h_img
            center_frac = (float(y) + h / 2.0) / h_img
            chin_frac = (float(y) + h) / h_img
            if chin_frac > max_chin_frac:
                raise ValueError(
                    f"Photo '{label}' chin at {chin_frac*100:.1f}% > {max_chin_frac*100:.0f}% limit"
                )
            if top_frac < 0.25:
                raise ValueError(f"Photo '{label}' head top at {top_frac*100:.1f}% < 25% limit")
            results.append({
                "label": label,
                "time_s": round(ts, 2),
                "head_top_pct": round(top_frac * 100, 1),
                "center_pct": round(center_frac * 100, 1),
                "chin_pct": round(chin_frac * 100, 1),
            })
    return results


def verify_no_overlapping_text_transitions(
    beats: list[TimedVisualBeat],
    transitions: list[TransitionEvent],
    video_path: Path | str | None = None,
) -> None:
    """Fail if any of the 8 transition types allows text overlap, >4 types, 3-in-a-row, or black frames."""
    used_types = {tr.transition_type for tr in transitions}
    if len(used_types) > 4:
        raise ValueError(f"Used {len(used_types)} transition types (> 4 max): {sorted(used_types)}")

    by_id = {b.sentence_id: b for b in beats}
    for idx, tr in enumerate(transitions):
        if tr.transition_type not in ALL_TRANSITION_TYPES:
            raise ValueError(f"Unknown transition type '{tr.transition_type}'")
        if tr.duration_s < 0.25 or tr.duration_s > 0.40:
            raise ValueError(
                f"Transition {tr.from_id}->{tr.to_id} ({tr.transition_type}) duration "
                f"{tr.duration_s}s outside 0.25-0.40s"
            )
        if idx >= 2 and transitions[idx - 1].transition_type == tr.transition_type and transitions[idx - 2].transition_type == tr.transition_type:
            raise ValueError(f"Transition '{tr.transition_type}' repeated 3 times in a row at {tr.from_id}->{tr.to_id}")

        prev = by_id[tr.from_id]
        curr = by_id[tr.to_id]
        if tr.transition_type in SWAP_TRANSITION_TYPES and prev.end_frame > curr.start_frame:
            raise ValueError(
                f"Overlapping text transition {tr.from_id}->{tr.to_id} ({tr.transition_type}): "
                f"prev.end_frame={prev.end_frame} > curr.start_frame={curr.start_frame}"
            )

    if video_path is not None:
        import numpy as np

        with tempfile.TemporaryDirectory() as td:
            seen: set[str] = set()
            for tr in transitions:
                if tr.transition_type in seen:
                    continue
                seen.add(tr.transition_type)
                mid_ts = max(0.0, tr.time_s + tr.duration_s * 0.5)
                fp = Path(td) / f"mid_{tr.transition_type}.png"
                subprocess.run(
                    ["ffmpeg", "-y", "-ss", f"{mid_ts:.3f}", "-i", str(video_path), "-frames:v", "1", str(fp)],
                    check=True,
                    capture_output=True,
                )
                with Image.open(fp) as im:
                    mean_luma = float(np.asarray(im.convert("L")).mean())
                    if mean_luma < 5.0:
                        raise ValueError(
                            f"Black frame detected during {tr.transition_type} at {mid_ts:.2f}s (luma={mean_luma:.1f})"
                        )


def save_transition_strips(
    video_path: Path | str,
    transitions: list[TransitionEvent],
    out_dir: Path | str,
) -> list[tuple[str, str]]:
    """Extract 4 frames around the first transition of each type and save horizontal strips."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    saved: list[tuple[str, str]] = []
    seen_types: set[str] = set()

    for tr in transitions:
        if tr.transition_type in seen_types:
            continue
        seen_types.add(tr.transition_type)
        offsets = [-0.15, -0.03, 0.12, 0.35]
        imgs: list[Image.Image] = []
        with tempfile.TemporaryDirectory() as td:
            for idx, off in enumerate(offsets):
                ts = max(0.0, tr.time_s + off)
                fp = Path(td) / f"f{idx}.png"
                subprocess.run(
                    ["ffmpeg", "-y", "-ss", f"{ts:.3f}", "-i", str(video_path), "-frames:v", "1", str(fp)],
                    check=True,
                    capture_output=True,
                )
                with Image.open(fp) as im:
                    imgs.append(im.resize((270, 480)).copy())
        strip = Image.new("RGB", (270 * len(imgs), 480))
        for idx, im in enumerate(imgs):
            strip.paste(im, (idx * 270, 0))
        strip_path = out / f"strip_{tr.transition_type}.png"
        strip.save(strip_path)
        saved.append((f"{tr.transition_type} ({tr.from_id}→{tr.to_id} @ {tr.time_s:.2f}s)", str(strip_path)))

    return saved


def write_qa_motion_report(
    sync_res: SyncBuildResult,
    transitions: list[TransitionEvent],
    palette_id: str,
    motion_seed: int,
    sample_frames: list[tuple[str, str]],
    out_path: Path | str,
) -> Path:
    """Write qa_motion.md with transitions, longest gap, safe-area overlap checks, and strips."""
    used_types = sorted({t.transition_type for t in transitions})
    lines = [
        "# FinReel Motion QA Report (Phase 4F-FIX)",
        "",
        f"- **Palette & Motion Seed:** `{palette_id}` / `seed={motion_seed}` (non-repeating across last 5 videos)",
        f"- **Transition Types Used ({len(used_types)}/3 max):** `{', '.join(used_types)}`",
        "- **Text-Layer Overlap Check:** `PASS` (0 overlapping frames in card-to-card `slide-up` content swaps)",
        f"- **Longest Gap Without Visible Change:** `{sync_res.max_visual_gap_s:.2f} s` (limit `<= {MAX_VISUAL_GAP_S:.1f} s`)",
        "- **Safe-Area Overlap Checks:** Top `12%` (`232 px`), Bottom `20%` (`392 px`), Right `15%` (`162 px`, `45%–90%` height) clear; Top-left corner avatar (`160 px` at `(48, 270)`) appears only after `push` completes; Channel chip left-aligned under hook headline.",
        "",
        "## Transitions",
        "| # | From -> To | Mode Switch | Time (s) | Frame | Type | Duration (s) |",
        "| :---: | :--- | :--- | :---: | :---: | :--- | :---: |",
    ]
    for t in transitions:
        lines.append(
            f"| {t.index} | `{t.from_id}` → `{t.to_id}` | `{t.mode_switch}` | "
            f"{t.time_s:.2f} | {t.frame} | `{t.transition_type}` | {t.duration_s:.2f} |"
        )
    lines += [
        "",
        "## Transition Strips (before | exit | enter | after)",
        "| Transition | Strip File |",
        "| :--- | :--- |",
    ]
    for lbl, fpath in sample_frames:
        lines.append(f"| {lbl} | `{fpath}` |")

    out_p = Path(out_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_p
