"""Per-video variety selection and storyboard variety validation rules."""

from __future__ import annotations

from src.script.schema import Storyboard, VarietyStyle

PALETTE_VARIANTS = ("classic-cream", "warm-sand", "ink-coral", "sage-cream")
FONT_PAIRINGS = ("instrument-jakarta", "playfair-inter", "cormorant-dm", "newsreader-outfit")
MOTION_STYLES = ("crisp-spring", "smooth-glide", "snappy-pop")
PHOTO_DIRECTIONS = ("zoom-in", "zoom-out", "pan-left", "pan-right")


def pick_variety_style(seed: int) -> VarietyStyle:
    """Deterministically pick palette, font pairing, motion style, and photo direction from seed."""
    s = abs(int(seed))
    return VarietyStyle(
        seed=seed,
        palette_variant=PALETTE_VARIANTS[s % len(PALETTE_VARIANTS)],
        font_pairing=FONT_PAIRINGS[(s // 2) % len(FONT_PAIRINGS)],
        motion_style=MOTION_STYLES[(s // 3) % len(MOTION_STYLES)],
        photo_motion_direction=PHOTO_DIRECTIONS[s % len(PHOTO_DIRECTIONS)],
    )


def validate_variety(storyboard: Storyboard) -> None:
    """Reject a storyboard that repeats the same component back-to-back or lacks visual variety."""
    scenes = storyboard.scenes
    for prev, curr in zip(scenes, scenes[1:]):
        if prev.component == curr.component:
            raise ValueError(
                f"Variety rule failed: component '{curr.component}' used twice in a row "
                f"(scenes '{prev.id}' and '{curr.id}')."
            )

    distinct_components = {s.component for s in scenes}
    if len(distinct_components) < 3:
        raise ValueError(
            f"Variety rule failed: expected at least 3 distinct components, got {len(distinct_components)}."
        )
