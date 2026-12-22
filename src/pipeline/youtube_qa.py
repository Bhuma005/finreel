"""Local pre-render checks for YouTube originality and accessibility safeguards.

These checks do not promise YouTube Partner Program approval.  They prevent
known production mistakes: subtitles that differ from narration and visually
identical adjacent beats that make a reel look templated.
"""

from __future__ import annotations

import json
import re
from typing import Any


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).casefold()


def validate_render_specs(specs: list[Any]) -> None:
    """Require readable verbatim subtitles and non-identical adjacent visuals."""
    if not specs:
        raise ValueError("YouTube QA failed: the reel has no narration or subtitle cues.")

    previous_visual: str | None = None
    for spec in specs:
        narration = _normalise(str(spec.voice_text))
        subtitle = _normalise(str(spec.caption))
        if not narration or not subtitle:
            raise ValueError(f"YouTube QA failed: {spec.sentence_id} has an empty narration or subtitle.")
        if narration != subtitle:
            raise ValueError(
                f"YouTube QA failed: subtitle for {spec.sentence_id} must exactly match the spoken narration."
            )
        if len(subtitle) > 180:
            raise ValueError(f"YouTube QA failed: subtitle for {spec.sentence_id} is too long (max 180 characters).")

        visual = json.dumps(
            {"component": spec.component, "data": spec.data, "scene_mode": spec.scene_mode},
            sort_keys=True,
            default=str,
        )
        if visual == previous_visual:
            raise ValueError(
                f"YouTube QA failed: {spec.sentence_id} repeats the preceding visual exactly."
            )
        previous_visual = visual
