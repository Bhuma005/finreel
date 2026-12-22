"""Original per-video narrative plans; no fixed template library."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class ReelFormat:
    """A one-off creative brief derived from this video's idea, not a reusable template."""

    format_id: str
    label: str
    beats: tuple[str, str, str, str, str]
    layout_mode: str
    preferred_cards: tuple[str, ...]
    pacing_note: str


_ARCS = (
    ("curiosity-led evidence story", ("hook", "question", "calculation", "comparison", "cta"), ("CalculatorPanel", "LineChart", "Comparison")),
    ("before-and-after money scenario", ("hook", "setup", "problem", "lesson", "cta"), ("Timeline", "MoneyStack", "StepList")),
    ("misconception investigation", ("hook", "myth", "reality", "proof", "cta"), ("MythFact", "BarChart", "TermCard")),
    ("decision-path explainer", ("hook", "rule", "formula", "source_example", "cta"), ("FlowDiagram", "CalculatorPanel", "Checklist")),
    ("viewer-question breakdown", ("hook", "viewer_question", "breakdown", "takeaway", "cta"), ("TermCard", "Comparison", "StepList")),
    ("small-habit cause-and-effect story", ("hook", "problem", "concept", "example", "cta"), ("BigNumber", "ProgressRing", "Timeline")),
)
_LAYOUTS = ("classic-card", "split-screen", "dark-kinetic", "editorial-banner", "presenter-side", "minimal-grid")


def create_original_format(idea: str, seed: int = 0) -> ReelFormat:
    """Build a fresh format ID and creative brief from the current video idea."""
    fingerprint = hashlib.sha256(f"{idea.strip().casefold()}:{seed}".encode("utf-8")).hexdigest()
    n = int(fingerprint[:8], 16)
    label, beats, cards = _ARCS[n % len(_ARCS)]
    return ReelFormat(
        format_id=f"original-{fingerprint[:12]}",
        label=f"Original {label}",
        beats=beats,
        layout_mode=_LAYOUTS[(n // len(_ARCS)) % len(_LAYOUTS)],
        preferred_cards=cards,
        pacing_note=("Create a distinct hook, example, visual sequence, and takeaway for this exact idea. "
                     "Do not reuse wording, scene order, or stock visual queries from prior reels."),
    )


# Backward compatibility for previously saved storyboards and API callers.
FormatId = str
LayoutMode = str
FORMAT_LIBRARY = {name: ReelFormat(name, name, beats, _LAYOUTS[i], cards, "") for i, (name, beats, cards) in enumerate(_ARCS)}


def pick_next_format(last_format: str | None = None, seed: int = 0) -> ReelFormat:
    return create_original_format(last_format or "new reel", seed)
