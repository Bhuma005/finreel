"""Tests for Step C (8-transition planner + overlap QA) and Step D (Pexels scorer + contact sheet)."""

from __future__ import annotations

import io
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.pipeline.motion_qa import (
    ALL_TRANSITION_TYPES,
    plan_transitions,
    verify_no_overlapping_text_transitions,
)
from src.pipeline.sync import TimedVisualBeat
from src.vision.pexels import (
    build_pexels_query_from_idea,
    is_rejected_pexels_photo,
    pick_best_pexels_background,
    save_pexels_contact_sheet,
    score_pexels_photo,
)


def _beat(idx: int, mode: str, tag: str, comp: str = "BigNumber") -> TimedVisualBeat:
    return TimedVisualBeat(
        sentence_id=f"s{idx}",
        beat="point",
        start_sec=idx * 3.0,
        end_sec=(idx + 1) * 3.0,
        start_frame=idx * 90,
        end_frame=(idx + 1) * 90,
        caption=f"Cap {idx}",
        header="H",
        tag=tag,
        component=comp,
        data={},
        photo_mode="cutout",
        gap_since_last_change=0.0,
        scene_mode=mode,
    )


def test_plan_transitions_relationship_and_limits() -> None:
    beats = [
        _beat(0, "photo", "HOOK"),
        _beat(1, "visual", "RD", "BigNumber"),
        _beat(2, "visual", "RD", "Comparison"),
        _beat(3, "visual", "RD", "Checklist"),
        _beat(4, "visual", "RD", "StepList"),
        _beat(5, "visual", "SIP", "CalculatorPanel"),
        _beat(6, "photo", "CTA"),
    ]
    trs = plan_transitions(beats, seed=2, max_types=4)
    types = [t.transition_type for t in trs]
    assert len(set(types)) <= 4
    assert all(t in ALL_TRANSITION_TYPES for t in types)
    assert trs[0].transition_type == "zoom-through"
    assert trs[-1].transition_type == "iris"
    for i in range(2, len(types)):
        assert not (types[i] == types[i - 1] == types[i - 2])
    verify_no_overlapping_text_transitions(beats, trs)


def test_pexels_rejects_people_and_low_res() -> None:
    assert is_rejected_pexels_photo({"width": 800, "height": 1200, "alt": "coins"}) is not None
    assert is_rejected_pexels_photo({"width": 1920, "height": 1080, "alt": "coins"}) is not None
    assert is_rejected_pexels_photo({"width": 1200, "height": 2000, "alt": "smiling man with coins"}) is not None
    assert is_rejected_pexels_photo({"width": 1200, "height": 2000, "alt": "AI generated chart"}) is not None
    assert is_rejected_pexels_photo({"width": 1200, "height": 2000, "alt": "dark wooden desk coins"}) is None


def test_pexels_score_and_contact_sheet(tmp_path: Path) -> None:
    im = Image.new("RGB", (200, 350), (24, 28, 36))
    buf = io.BytesIO()
    im.save(buf, format="JPEG")
    photo = {
        "id": 999,
        "width": 1200,
        "height": 2000,
        "alt": "dark desk finance coins",
        "url": "https://pexels.com/photo/999",
        "photographer": "Jane",
        "photographer_url": "https://pexels.com/@jane",
        "src": {"large2x": "https://x/l.jpg", "medium": "https://x/m.jpg"},
    }
    scored = score_pexels_photo(photo, buf.getvalue(), ["finance", "coins", "dark"])
    assert 0 <= scored.score <= 100
    assert scored.score >= 60.0
    sheet = save_pexels_contact_sheet([(scored, buf.getvalue())], tmp_path / "contact_sheet.png")
    assert sheet.is_file()
    assert "dark" in build_pexels_query_from_idea("SIP vs RD 10 years")


def test_pick_best_pexels_returns_none_without_key(monkeypatch) -> None:
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    assert pick_best_pexels_background("SIP vs RD") is None
