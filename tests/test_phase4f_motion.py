"""Phase 4F tests: transition budget (<=2 types), seed non-repetition (last 5), qa_motion.md."""

from __future__ import annotations

from pathlib import Path

from src.pipeline.motion_qa import (
    TRANSITION_DURATION_S,
    pick_non_repeating_seed,
    plan_transitions,
    verify_no_overlapping_text_transitions,
    write_qa_motion_report,
)
from src.pipeline.sync import SyncBuildResult, TimedVisualBeat


def _beat(sid: str, start: float, end: float, mode: str = "visual") -> TimedVisualBeat:
    return TimedVisualBeat(
        sentence_id=sid,
        beat="concept",
        start_sec=start,
        end_sec=end,
        start_frame=round(start * 30),
        end_frame=round(end * 30),
        caption="test",
        header="H",
        tag="T",
        component="BigNumber",
        data={},
        photo_mode="full_zoom",
        gap_since_last_change=round(end - start, 3),
        scene_mode=mode,  # type: ignore[arg-type]
    )


def test_transition_planner_uses_at_most_two_types_and_no_hard_cuts() -> None:
    beats = [
        _beat("s1", 0.0, 2.5, "photo"),
        _beat("s2", 2.5, 5.0, "visual"),
        _beat("s3", 5.0, 7.5, "visual"),
        _beat("s4", 7.5, 10.0, "photo"),
    ]
    events = plan_transitions(beats, transition_pair=("push", "slide-up"))
    assert len(events) == 3
    assert {e.transition_type for e in events} <= {"push", "slide-up"}
    assert all(0.25 <= e.duration_s <= 0.40 for e in events)
    assert events[0].transition_type == "push"
    assert events[1].transition_type == "slide-up"
    assert events[0].duration_s == TRANSITION_DURATION_S
    verify_no_overlapping_text_transitions(beats, events)


def test_pick_non_repeating_seed_avoids_last_5(tmp_path: Path) -> None:
    hist = tmp_path / "seed_history.json"
    seen: list[tuple[str, int]] = []
    for _ in range(5):
        seen.append(pick_non_repeating_seed(hist))
    assert len(set(seen)) == 5
    sixth = pick_non_repeating_seed(hist)
    assert sixth not in seen


def test_write_qa_motion_report(tmp_path: Path) -> None:
    beats = [_beat("s1", 0.0, 2.5, "photo"), _beat("s2", 2.5, 5.0, "visual")]
    sync_res = SyncBuildResult(
        wav_path=tmp_path / "a.wav",
        total_seconds=5.0,
        total_frames=150,
        visual_changes=2,
        max_visual_gap_s=2.5,
        beats=beats,
    )
    events = plan_transitions(beats)
    out = write_qa_motion_report(
        sync_res,
        events,
        palette_id="cream_coral",
        motion_seed=1,
        sample_frames=[("push_before", "a.png"), ("push_after", "b.png")],
        out_path=tmp_path / "qa_motion.md",
    )
    txt = out.read_text(encoding="utf-8")
    assert "cream_coral" in txt
    assert "push" in txt
    assert "2.50 s" in txt
