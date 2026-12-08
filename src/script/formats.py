"""6 distinct YouTube-policy-safe FinReel formats with non-repeating rotation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

FormatId = Literal[
    "myth_vs_fact",
    "what_if_calculator",
    "case_study",
    "rule_explainer",
    "mistake_checklist",
    "comment_reply",
]

LayoutMode = Literal[
    "classic-card",
    "split-screen",
    "dark-kinetic",
    "editorial-banner",
    "presenter-side",
    "minimal-grid",
]


@dataclass(frozen=True)
class ReelFormat:
    """Structure, visual layout, and card preferences for one FinReel format."""

    format_id: FormatId
    label: str
    beats: tuple[str, str, str, str, str]
    layout_mode: LayoutMode
    preferred_cards: tuple[str, ...]
    pacing_note: str


FORMAT_LIBRARY: dict[FormatId, ReelFormat] = {
    "myth_vs_fact": ReelFormat(
        format_id="myth_vs_fact",
        label="Myth vs Fact",
        beats=("hook", "myth", "reality", "proof", "cta"),
        layout_mode="split-screen",
        preferred_cards=("MythFact", "Comparison", "BarChart"),
        pacing_note="Punchy myth bust with side-by-side reality and verified proof.",
    ),
    "what_if_calculator": ReelFormat(
        format_id="what_if_calculator",
        label="What-If Calculator",
        beats=("hook", "question", "calculation", "comparison", "cta"),
        layout_mode="dark-kinetic",
        preferred_cards=("CalculatorPanel", "LineChart", "Comparison"),
        pacing_note="Curiosity question followed by deterministic math and visual comparison.",
    ),
    "case_study": ReelFormat(
        format_id="case_study",
        label="Public Data Case Study",
        beats=("hook", "setup", "data", "lesson", "cta"),
        layout_mode="editorial-banner",
        preferred_cards=("Timeline", "BarChart", "BigNumber"),
        pacing_note="Real-world public scenario, numbers breakdown, and practical takeaway.",
    ),
    "rule_explainer": ReelFormat(
        format_id="rule_explainer",
        label="Rule Explainer + Sources",
        beats=("hook", "rule", "formula", "source_example", "cta"),
        layout_mode="classic-card",
        preferred_cards=("CalculatorPanel", "FlowDiagram", "StepList"),
        pacing_note="Clear rule definition, formula breakdown, and cited public example.",
    ),
    "mistake_checklist": ReelFormat(
        format_id="mistake_checklist",
        label="Mistake Checklist",
        beats=("hook", "mistake_1", "mistake_2", "fix", "cta"),
        layout_mode="minimal-grid",
        preferred_cards=("Checklist", "StepList", "Comparison"),
        pacing_note="Fast mistake audit with actionable corrective checklist.",
    ),
    "comment_reply": ReelFormat(
        format_id="comment_reply",
        label="Viewer Comment Reply",
        beats=("hook", "viewer_question", "breakdown", "takeaway", "cta"),
        layout_mode="presenter-side",
        preferred_cards=("TermCard", "FlowDiagram", "Checklist"),
        pacing_note="Direct answer to a viewer question as a fellow learner.",
    ),
}

FORMAT_ORDER: tuple[FormatId, ...] = (
    "myth_vs_fact",
    "what_if_calculator",
    "case_study",
    "rule_explainer",
    "mistake_checklist",
    "comment_reply",
)


def pick_next_format(last_format: str | None = None, seed: int = 0) -> ReelFormat:
    """Select the next format deterministically while never repeating `last_format` twice in a row."""
    pool = [fid for fid in FORMAT_ORDER if fid != (last_format or "").strip()]
    chosen_id = pool[abs(int(seed)) % len(pool)]
    return FORMAT_LIBRARY[chosen_id]
