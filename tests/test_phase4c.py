"""Phase 4C tests: photo schedule ≤33%, scene_mode propagation, voice polish v2 flags."""

from __future__ import annotations

import pytest

from src.pipeline.sync import (
    MAX_PHOTO_FRACTION,
    MAX_VISUAL_GAP_S,
    SentenceSpec,
    SyncBuildResult,
    TimedVisualBeat,
    write_sync_report,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_beat(sid: str, start: float, end: float, scene_mode: str = "visual") -> TimedVisualBeat:
    fps = 30
    return TimedVisualBeat(
        sentence_id=sid,
        beat="hook",
        start_sec=start,
        end_sec=end,
        start_frame=round(start * fps),
        end_frame=round(end * fps),
        caption="test",
        header="H",
        tag="T",
        component="BigNumber",
        data={"value": 1},
        photo_mode="full_zoom",
        gap_since_last_change=round(end - start, 3),
        scene_mode=scene_mode,  # type: ignore[arg-type]
    )


def _make_result(beats: list[TimedVisualBeat], total_seconds: float = 48.0) -> SyncBuildResult:
    from pathlib import Path
    photo_total = sum(b.end_sec - b.start_sec for b in beats if b.scene_mode == "photo")
    return SyncBuildResult(
        wav_path=Path("dummy.wav"),
        total_seconds=total_seconds,
        total_frames=round(total_seconds * 30),
        visual_changes=len(beats),
        max_visual_gap_s=max((b.gap_since_last_change for b in beats), default=0.0),
        photo_total_seconds=round(photo_total, 2),
        photo_fraction=round(photo_total / total_seconds, 3),
        beats=beats,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestPhotoFractionEnforcement:
    """Photo beats must not exceed MAX_PHOTO_FRACTION (0.33) of total time."""

    def test_photo_fraction_within_limit(self):
        """3 photo slots totalling ~15s in 48s = 31% → OK."""
        beats = [
            _make_beat("s01", 0.0, 5.0, "photo"),    # 5s
            _make_beat("s02", 5.0, 10.0, "visual"),
            _make_beat("s03", 10.0, 15.0, "visual"),
            _make_beat("s04", 15.0, 20.0, "visual"),
            _make_beat("s05", 20.0, 24.0, "photo"),  # 4s
            _make_beat("s06", 24.0, 30.0, "visual"),
            _make_beat("s07", 30.0, 36.0, "visual"),
            _make_beat("s08", 36.0, 42.0, "visual"),
            _make_beat("s09", 42.0, 48.0, "photo"),  # 6s
        ]
        result = _make_result(beats, total_seconds=48.0)
        # photo total = 15s / 48s = 0.3125 ≤ 0.33
        assert result.photo_fraction <= MAX_PHOTO_FRACTION, (
            f"photo_fraction={result.photo_fraction} exceeds limit {MAX_PHOTO_FRACTION}"
        )
        assert result.photo_total_seconds == pytest.approx(15.0, abs=0.1)

    def test_photo_fraction_exceeds_limit_detected(self):
        """Photo time > 33% can be computed and checked."""
        beats = [
            _make_beat("s01", 0.0, 10.0, "photo"),
            _make_beat("s02", 10.0, 20.0, "photo"),
            _make_beat("s03", 20.0, 30.0, "photo"),
            _make_beat("s04", 30.0, 40.0, "visual"),
        ]
        result = _make_result(beats, total_seconds=40.0)
        # photo = 30s / 40s = 0.75 → exceeds
        assert result.photo_fraction > MAX_PHOTO_FRACTION


class TestSceneModePropagation:
    """scene_mode is stored in TimedVisualBeat and written to sync_report.md."""

    def test_scene_mode_in_beat(self):
        b_photo  = _make_beat("s01", 0.0, 5.0, "photo")
        b_visual = _make_beat("s02", 5.0, 10.0, "visual")
        assert b_photo.scene_mode == "photo"
        assert b_visual.scene_mode == "visual"

    def test_sync_report_includes_scene_mode(self, tmp_path):
        beats = [
            _make_beat("s01", 0.0, 5.0, "photo"),
            _make_beat("s02", 5.0, 10.0, "visual"),
        ]
        result = _make_result(beats, total_seconds=10.0)
        report_path = tmp_path / "sync_report.md"
        write_sync_report(result, report_path)
        text = report_path.read_text(encoding="utf-8")
        assert "photo" in text
        assert "visual" in text
        assert "Photo time" in text


class TestSentenceSpecSceneMode:
    """SentenceSpec accepts scene_mode field with correct default."""

    def test_default_scene_mode_is_visual(self):
        spec = SentenceSpec(
            sentence_id="x",
            beat="hook",
            voice_text="test",
            caption="test",
            header="H",
            tag="T",
            component="BigNumber",
            data={},
        )
        assert spec.scene_mode == "visual"

    def test_photo_scene_mode_accepted(self):
        spec = SentenceSpec(
            sentence_id="x",
            beat="hook",
            voice_text="test",
            caption="test",
            header="H",
            tag="T",
            component="BigNumber",
            data={},
            scene_mode="photo",
        )
        assert spec.scene_mode == "photo"


class TestSyncReportPhotoLine:
    """sync_report.md must include photo fraction and ≤33% status."""

    def test_report_has_photo_fraction_line(self, tmp_path):
        beats = [_make_beat("s01", 0.0, 5.0, "photo"), _make_beat("s02", 5.0, 48.0, "visual")]
        result = _make_result(beats, 48.0)
        path = tmp_path / "report.md"
        write_sync_report(result, path)
        txt = path.read_text(encoding="utf-8")
        assert "%" in txt
        assert "33%" in txt
