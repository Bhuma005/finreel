"""Unit tests for Phase 1 voice helpers: chunker, cache, and reference validator."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from src.voice.helpers import (
    EXPECTED_SAMPLE_RATE,
    ChunkAudioCache,
    compute_chunk_hash,
    join_chunks_with_pauses,
    normalize_loudness,
    split_into_chunks,
    validate_reference_clip,
)


def _write_tone_wav(
    path: Path,
    duration_s: float = 8.0,
    sr: int = EXPECTED_SAMPLE_RATE,
    channels: int = 1,
    amplitude: float = 0.2,
) -> Path:
    t = np.linspace(0, duration_s, int(sr * duration_s), endpoint=False, dtype=np.float32)
    wave = amplitude * np.sin(2 * np.pi * 220.0 * t).astype(np.float32)
    if channels > 1:
        wave = np.column_stack([wave] * channels)
    sf.write(str(path), wave, samplerate=sr)
    return path


def test_split_into_chunks_groups_two_sentences() -> None:
    text = "నమస్కారం! ఈ రోజు ఎస్ఐపీ గురించి తెలుసుకుందాం. ఇది చాలా సులభం. చివరి మాట."
    chunks = split_into_chunks(text, max_sentences=2)
    assert len(chunks) == 2
    assert chunks[0] == "నమస్కారం! ఈ రోజు ఎస్ఐపీ గురించి తెలుసుకుందాం."
    assert chunks[1] == "ఇది చాలా సులభం. చివరి మాట."


def test_split_into_chunks_empty_returns_empty() -> None:
    assert split_into_chunks("   ") == []


def test_chunk_cache_roundtrip_and_hash_sensitivity(tmp_path: Path) -> None:
    cache = ChunkAudioCache(cache_dir=tmp_path / "cache")
    ref_bytes = b"fake-ref-audio"
    key1 = compute_chunk_hash("hello", ref_bytes, "ref text", {"sr": 24000})
    key2 = compute_chunk_hash("hello!", ref_bytes, "ref text", {"sr": 24000})
    key3 = compute_chunk_hash("hello", b"other-ref", "ref text", {"sr": 24000})

    assert key1 != key2
    assert key1 != key3
    assert cache.get(key1) is None

    sample = np.array([0.1, -0.2, 0.3], dtype=np.float32)
    cache.put(key1, sample, sample_rate=EXPECTED_SAMPLE_RATE)
    loaded = cache.get(key1)
    assert loaded is not None
    assert np.allclose(loaded, sample, atol=1e-4)


def test_validate_reference_clip_accepts_valid_clip(tmp_path: Path) -> None:
    wav = _write_tone_wav(tmp_path / "ref.wav", duration_s=8.0, sr=24000, channels=1, amplitude=0.2)
    txt = tmp_path / "ref.txt"
    txt.write_text("నమస్కారం, ఇది పరీక్ష.", encoding="utf-8")

    info = validate_reference_clip(wav, txt)
    assert info.sample_rate == 24000
    assert info.channels == 1
    assert 7.9 <= info.duration_seconds <= 8.1


@pytest.mark.parametrize(
    ("kwargs", "err_match"),
    [
        ({"channels": 2}, "mono"),
        ({"sr": 16000}, "24000 Hz"),
        ({"duration_s": 3.0}, "5.0-15.0 s"),
        ({"duration_s": 16.5}, "5.0-15.0 s"),
        ({"amplitude": 0.0001}, "silent"),
        ({"amplitude": 1.0}, "clipped"),
    ],
)
def test_validate_reference_clip_rejects_invalid_clips(
    tmp_path: Path, kwargs: dict, err_match: str
) -> None:
    wav = _write_tone_wav(tmp_path / "bad.wav", **kwargs)
    with pytest.raises(ValueError, match=err_match):
        validate_reference_clip(wav)


def test_join_and_normalize_loudness() -> None:
    c1 = np.full(2400, 0.05, dtype=np.float32)
    c2 = np.full(2400, -0.05, dtype=np.float32)
    joined = join_chunks_with_pauses([c1, c2], sample_rate=24000, pause_seconds=0.1)
    assert len(joined) == 2400 + 2400 + 2400
    norm = normalize_loudness(joined, target_rms=0.1, peak_limit=0.95)
    assert float(np.max(np.abs(norm))) <= 0.95 + 1e-6
