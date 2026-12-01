"""Phase 4E tests: 7.8 kHz tone regression, audio render gate, license validation, beat snapping."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from src.pipeline.sync import _apply_voice_polish_v2
from src.voice.audio_library import LicenseValidationError, load_licensed_library
from src.voice.audio_qa import (
    TONE_SHARE_LIMIT_DB,
    AudioGateError,
    AudioQAMetrics,
    analyze_narrowband_tone,
    enforce_audio_gate,
)
from src.voice.helpers import EXPECTED_SAMPLE_RATE
from src.voice.music_sync import snap_cuts_to_beats


def test_voice_polish_v2_no_7800hz_oscillation(tmp_path: Path) -> None:
    """Regression test: treble shelf must not self-oscillate at ~7.8 kHz."""
    sr = EXPECTED_SAMPLE_RATE
    t = np.linspace(0.0, 2.0, sr * 2, endpoint=False, dtype=np.float32)
    # Speech-like harmonic signal around 180 Hz + 540 Hz
    sig = 0.25 * np.sin(2.0 * np.pi * 180.0 * t) + 0.12 * np.sin(2.0 * np.pi * 540.0 * t)
    in_wav = tmp_path / "in.wav"
    out_wav = tmp_path / "out.wav"
    sf.write(str(in_wav), sig, sr)

    _apply_voice_polish_v2(in_wav, out_wav)
    share_db, peak_hz, _, _ = analyze_narrowband_tone(out_wav)
    assert share_db <= TONE_SHARE_LIMIT_DB, f"7.7-7.9 kHz tone leaked: {share_db} dB (peak {peak_hz} Hz)"
    assert not (7600.0 <= peak_hz <= 8000.0), f"Unexpected narrowband peak at {peak_hz} Hz"


def test_audio_gate_rejects_7800hz_tone_and_bad_lufs_and_tp(tmp_path: Path) -> None:
    """Render gate must fail on 7.8 kHz tone, out-of-range LUFS, or true peak > -1.5 dBFS."""
    sr = EXPECTED_SAMPLE_RATE
    t = np.linspace(0.0, 1.0, sr, endpoint=False, dtype=np.float32)
    whine = 0.3 * np.sin(2.0 * np.pi * 7800.0 * t)
    whine_wav = tmp_path / "whine.wav"
    sf.write(str(whine_wav), whine, sr)

    share_db, pk_hz, pk_prom, clips = analyze_narrowband_tone(whine_wav)
    assert share_db > TONE_SHARE_LIMIT_DB

    bad_metrics = AudioQAMetrics(
        path=whine_wav,
        duration_s=1.0,
        sample_rate=sr,
        lufs=-14.0,
        lra=4.0,
        true_peak_dbfs=-2.0,
        tone_band_share_db=share_db,
        strongest_peak_hz=pk_hz,
        strongest_peak_prominence_db=pk_prom,
        clipping_count=clips,
    )
    with pytest.raises(AudioGateError, match="7.7-7.9 kHz"):
        enforce_audio_gate(bad_metrics, is_voice_stem=True)

    quiet_metrics = AudioQAMetrics(
        path=whine_wav,
        duration_s=1.0,
        sample_rate=sr,
        lufs=-27.7,
        lra=4.0,
        true_peak_dbfs=-1.0,
        tone_band_share_db=-45.0,
        strongest_peak_hz=500.0,
        strongest_peak_prominence_db=10.0,
        clipping_count=0,
    )
    with pytest.raises(AudioGateError, match="LUFS"):
        enforce_audio_gate(quiet_metrics, is_voice_stem=True)


def test_license_loader_rejects_missing_and_unknown_platforms(tmp_path: Path) -> None:
    """Library loader must warn/reject files without complete license.json or with 'unknown' platform."""
    sr = EXPECTED_SAMPLE_RATE
    a1 = tmp_path / "no_lic.wav"
    sf.write(str(a1), np.zeros(1000, dtype=np.float32), sr)

    a2 = tmp_path / "unknown_plat.wav"
    sf.write(str(a2), np.zeros(1000, dtype=np.float32), sr)
    a2.with_suffix(".license.json").write_text(
        json.dumps(
            {
                "title": "Test",
                "artist": "Anon",
                "source_url": "https://example.com",
                "license_name": "Free",
                "license_url": "https://example.com/lic",
                "attribution_required": False,
                "attribution_text": "",
                "platforms_allowed": ["youtube", "unknown"],
                "downloaded_on": "2026-11-29",
                "bpm": 96,
                "mood": "calm",
            }
        ),
        encoding="utf-8",
    )

    valid, warnings = load_licensed_library(tmp_path)
    assert valid == []
    assert len(warnings) == 2


def test_snap_cuts_to_beats_adjusts_pauses_within_150ms() -> None:
    """Cut snapping adjusts pause lengths only and keeps offsets <= 0.15s when a beat is near."""
    # Beats every 2.5s (96 BPM bar)
    beats = [0.0, 2.5, 5.0, 7.5, 10.0]
    durs = [2.25, 2.35, 2.40]
    res = snap_cuts_to_beats(durs, base_pause_s=0.18, beat_times_s=beats, max_shift_s=0.15)
    # First cut raw = 2.25 + 0.18 = 2.43 -> snaps +0.07s to 2.50s
    assert abs(res.offsets_s[0]) <= 0.01
    assert res.cut_times_s[0] == pytest.approx(2.5, abs=0.01)
