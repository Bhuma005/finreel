"""Pydantic schema for FinReel storyboard JSON."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from src.script.formats import FORMAT_LIBRARY, FormatId, LayoutMode

BeatName = Literal[
    "hook",
    "problem",
    "concept",
    "example",
    "cta",
    "myth",
    "reality",
    "proof",
    "question",
    "calculation",
    "comparison",
    "setup",
    "data",
    "lesson",
    "rule",
    "formula",
    "source_example",
    "mistake_1",
    "mistake_2",
    "fix",
    "viewer_question",
    "breakdown",
    "takeaway",
]
ComponentName = Literal[
    "BigNumber",
    "BarChart",
    "LineChart",
    "Comparison",
    "Checklist",
    "Timeline",
    "MythFact",
    "CalculatorPanel",
    "FlowDiagram",
    "StepList",
    "MoneyStack",
    "ProgressRing",
    "FullScreenCard",
]

REQUIRED_DISCLAIMER = "Educational only, not investment advice."
REQUIRED_BEATS: tuple[BeatName, ...] = ("hook", "problem", "concept", "example", "cta")


class Scene(BaseModel):
    """Single visual + narration scene in the storyboard."""

    id: str
    beat: BeatName
    english_text: str = Field(..., min_length=3)
    telugu_text: str = Field(..., min_length=1)
    voice_text: str = Field(..., min_length=1)
    english_caption: str = Field(..., min_length=2)
    component: ComponentName
    component_data: dict[str, Any] = Field(default_factory=dict)
    seconds: float | None = None


class CalculationRecord(BaseModel):
    """Deterministic financial calculation computed by finance.py."""

    calc_type: str
    inputs: dict[str, Any]
    result: dict[str, Any]
    formula: str
    assumption: str


class VarietyStyle(BaseModel):
    """Per-video deterministic visual variety tokens."""

    seed: int
    palette_variant: str
    font_pairing: str
    motion_style: str
    photo_motion_direction: str


class Metadata(BaseModel):
    """YouTube Shorts / Instagram Reels metadata."""

    title: str = Field(..., min_length=3, max_length=100)
    description: str = Field(..., min_length=10)
    hashtags: list[str] = Field(..., min_length=5, max_length=8)

    @field_validator("description")
    @classmethod
    def must_end_with_disclaimer(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.endswith(REQUIRED_DISCLAIMER):
            raise ValueError(f"Description must end with '{REQUIRED_DISCLAIMER}'")
        return cleaned

    @field_validator("hashtags")
    @classmethod
    def normalize_hashtags(cls, tags: list[str]) -> list[str]:
        normalized = [t if t.startswith("#") else f"#{t}" for t in tags if t.strip()]
        if not (5 <= len(normalized) <= 8):
            raise ValueError("Metadata must include 5 to 8 hashtags.")
        return normalized


class Storyboard(BaseModel):
    """Complete validated storyboard JSON for a FinReel video."""

    idea: str = Field(..., min_length=2)
    title: str = Field(..., min_length=3)
    format_id: FormatId = "rule_explainer"
    layout_mode: LayoutMode = "classic-card"
    creator_take: str = ""
    sources: list[str] = Field(default_factory=lambda: ["SEBI Investor Education"])
    hook_options: list[str] = Field(default_factory=list)
    beats: list[BeatName]
    scenes: list[Scene] = Field(..., min_length=5)
    calculations: list[CalculationRecord] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    style: VarietyStyle
    metadata: Metadata

    @model_validator(mode="after")
    def validate_beats_and_scenes(self) -> "Storyboard":
        expected = FORMAT_LIBRARY[self.format_id].beats
        if tuple(self.beats) not in (REQUIRED_BEATS, expected):
            raise ValueError(f"beats must be {list(expected)} or {list(REQUIRED_BEATS)}, got {self.beats}")
        scene_beats = {s.beat for s in self.scenes}
        missing = [b for b in self.beats if b not in scene_beats]
        if missing:
            raise ValueError(f"Scenes missing required beats: {missing}")
        if not self.sources or len(self.sources) > 3:
            self.sources = (self.sources or ["SEBI Investor Education"])[:3]
        return self
