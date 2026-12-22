"""Unit tests for Phase 4B sync, FD/RD consistency, unsupported claims, and Pexels flag."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from src.pipeline.sync import SentenceSpec, synthesize_synced_reel, write_sync_report
from src.script.validators import (
    validate_beat_visual_numbers,
    validate_fd_rd_consistency,
    validate_no_unsupported_claims,
)
from src.vision.pexels import fetch_pexels_photo
from src.voice.engine import VoiceEngine


class FakeLongVoiceEngine(VoiceEngine):
    """Returns 4.2s audio for long sentences and 2.1s for short ones."""

    def synthesize(self, text: str, out_path: Path | str) -> float:
        import soundfile as sf

        dur = 4.2 if len(text) > 40 else 2.1
        arr = np.zeros(int(dur * 24000), dtype=np.float32)
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(p), arr, 24000)
        return dur


def test_fd_rd_consistency_and_unsupported_claims() -> None:
    with pytest.raises(ValueError, match="RD, not an FD"):
        validate_fd_rd_consistency("A monthly bank FD at 6.5% gives ₹8.4 lakh.", monthly_deposit=True)

    with pytest.raises(ValueError, match="Unsupported claim"):
        validate_no_unsupported_claims("Most people choose bank RD without checking.")


def test_beat_visual_numbers_must_match_spoken_text() -> None:
    allowed = {5000.0, 10.0, 844940.0, 1161695.0}
    validate_beat_visual_numbers(
        "SIP may reach ₹11,61,695 in 10 years",
        {"value": 1161695, "label": "Potential 10-year SIP"},
        allowed,
    )
    with pytest.raises(ValueError, match="Narration-visual mismatch"):
        validate_beat_visual_numbers(
            "Inflation lowers buying power over time",
            {"value": 844940, "label": "RD corpus"},
            allowed,
        )


def test_sync_splits_over_3s_sentence_and_writes_report(tmp_path: Path) -> None:
    specs = [
        SentenceSpec(
            sentence_id="s1",
            beat="hook",
            voice_text="Short hook?",
            caption="₹5,000/mo: RD vs SIP?",
            header="SIP vs RD",
            tag="10 YRS",
            component="BigNumber",
            data={"value": 5000},
        ),
        SentenceSpec(
            sentence_id="s2",
            beat="example",
            voice_text="This is a deliberately longer sentence that exceeds three seconds of speech.",
            caption="RD reaches ₹8.4L",
            header="RD 6.5%",
            tag="10 YRS",
            component="MoneyStack",
            data={"amount": "₹8.4L"},
            split_component="ProgressRing",
            split_data={"percent": 72, "label": "RD vs SIP"},
            split_caption="72% of SIP corpus",
        ),
    ]
    res = synthesize_synced_reel(specs, FakeLongVoiceEngine(), tmp_path / "out.wav")
    assert res.visual_changes == 3  # s1 + s2_a + s2_b
    assert res.max_visual_gap_s <= 3.0
    report = write_sync_report(res, tmp_path / "sync_report.md")
    text = report.read_text(encoding="utf-8")
    assert "FLAG >3s" not in text


def test_pexels_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENABLE_STOCK_MEDIA", raising=False)
    with pytest.raises(RuntimeError, match="disabled"):
        fetch_pexels_photo("finance")


def test_split_spoken_caption_is_not_repeated(tmp_path: Path) -> None:
    sentence = 'This longer spoken example explains why emergency savings can help with unexpected repairs.'
    spec = SentenceSpec(sentence_id='s1', beat='example', voice_text=sentence, caption=sentence,
                        header='Emergency savings', tag='EXAMPLE', component='TermCard', data={})
    result = synthesize_synced_reel([spec], FakeLongVoiceEngine(), tmp_path / 'voice.wav')
    assert len(result.beats) == 2
    assert ' '.join(beat.caption for beat in result.beats) == sentence
