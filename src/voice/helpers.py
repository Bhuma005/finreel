"""Helper utilities for reference validation, text chunking, caching, and audio post-processing."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

EXPECTED_SAMPLE_RATE = 24000
MIN_REF_DURATION_S = 5.0
MAX_REF_DURATION_S = 15.0
MIN_RMS_THRESHOLD = 0.005
CLIP_THRESHOLD = 0.999
MAX_CLIPPED_RATIO = 0.005


@dataclass(frozen=True)
class ReferenceInfo:
    """Validated metadata for a voice reference clip."""

    wav_path: Path
    sample_rate: int
    channels: int
    duration_seconds: float
    rms: float
    clipped_ratio: float


def validate_reference_clip(
    wav_path: Path | str,
    txt_path: Path | str | None = None,
) -> ReferenceInfo:
    """Validate that the reference clip is mono, 24 kHz, 5-15 s, not clipped, and not silent."""
    path = Path(wav_path)
    if not path.is_file():
        raise FileNotFoundError(f"Reference audio not found: {path}")

    info = sf.info(str(path))
    if info.channels != 1:
        raise ValueError(f"Reference audio must be mono (1 channel), got {info.channels}")
    if info.samplerate != EXPECTED_SAMPLE_RATE:
        raise ValueError(
            f"Reference audio must be {EXPECTED_SAMPLE_RATE} Hz, got {info.samplerate} Hz"
        )

    audio, sr = sf.read(str(path), dtype="float32", always_2d=False)
    duration = float(len(audio)) / float(sr)
    if duration < MIN_REF_DURATION_S or duration > MAX_REF_DURATION_S:
        raise ValueError(
            f"Reference audio duration must be {MIN_REF_DURATION_S}-{MAX_REF_DURATION_S} s, "
            f"got {duration:.2f} s"
        )

    rms = float(np.sqrt(np.mean(np.square(audio)))) if len(audio) > 0 else 0.0
    if rms < MIN_RMS_THRESHOLD:
        raise ValueError(f"Reference audio is too quiet/silent (RMS={rms:.5f})")

    clipped_ratio = float(np.mean(np.abs(audio) >= CLIP_THRESHOLD))
    if clipped_ratio > MAX_CLIPPED_RATIO:
        raise ValueError(
            f"Reference audio is clipped ({clipped_ratio * 100:.2f}% samples >= {CLIP_THRESHOLD})"
        )

    if txt_path is not None:
        tpath = Path(txt_path)
        if not tpath.is_file():
            raise FileNotFoundError(f"Reference transcript not found: {tpath}")
        if not tpath.read_text(encoding="utf-8").strip():
            raise ValueError(f"Reference transcript is empty: {tpath}")

    return ReferenceInfo(
        wav_path=path,
        sample_rate=sr,
        channels=info.channels,
        duration_seconds=duration,
        rms=rms,
        clipped_ratio=clipped_ratio,
    )


def split_into_chunks(text: str, max_sentences: int = 2) -> list[str]:
    """Split text into chunks of 1-2 sentences, preserving sentence-ending punctuation."""
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return []
    if max_sentences < 1:
        raise ValueError("max_sentences must be >= 1")

    # Split after sentence-ending punctuation followed by whitespace
    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", cleaned) if s.strip()]
    if not sentences:
        return [cleaned]

    chunks: list[str] = []
    for i in range(0, len(sentences), max_sentences):
        chunks.append(" ".join(sentences[i : i + max_sentences]))
    return chunks


def compute_chunk_hash(
    text: str,
    ref_audio_bytes: bytes,
    ref_text: str,
    settings: dict[str, Any] | None = None,
) -> str:
    """Return a deterministic SHA-256 hex digest for (text + reference clip + settings)."""
    hasher = hashlib.sha256()
    hasher.update(text.encode("utf-8"))
    hasher.update(b"\x00")
    hasher.update(ref_audio_bytes)
    hasher.update(b"\x00")
    hasher.update(ref_text.encode("utf-8"))
    hasher.update(b"\x00")
    serialized = json.dumps(settings or {}, sort_keys=True, ensure_ascii=False)
    hasher.update(serialized.encode("utf-8"))
    return hasher.hexdigest()


class ChunkAudioCache:
    """Disk cache storing synthesized 24 kHz float32 WAV chunks keyed by content hash."""

    def __init__(self, cache_dir: Path | str = "caches/voice") -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, key: str) -> Path:
        return self.cache_dir / f"{key}.wav"

    def get(self, key: str) -> np.ndarray | None:
        path = self._path_for(key)
        if not path.is_file():
            return None
        audio, _ = sf.read(str(path), dtype="float32", always_2d=False)
        return np.asarray(audio, dtype=np.float32)

    def put(self, key: str, audio: np.ndarray, sample_rate: int = EXPECTED_SAMPLE_RATE) -> Path:
        path = self._path_for(key)
        sf.write(str(path), np.asarray(audio, dtype=np.float32), samplerate=sample_rate)
        return path


def join_chunks_with_pauses(
    chunks: list[np.ndarray],
    sample_rate: int = EXPECTED_SAMPLE_RATE,
    pause_seconds: float = 0.22,
) -> np.ndarray:
    """Concatenate audio chunks with short silence pauses between them."""
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    if len(chunks) == 1:
        return np.asarray(chunks[0], dtype=np.float32)

    silence = np.zeros(int(round(sample_rate * pause_seconds)), dtype=np.float32)
    parts: list[np.ndarray] = []
    for idx, chunk in enumerate(chunks):
        parts.append(np.asarray(chunk, dtype=np.float32))
        if idx < len(chunks) - 1 and len(silence) > 0:
            parts.append(silence)
    return np.concatenate(parts)


def normalize_loudness(
    audio: np.ndarray,
    target_rms: float = 0.1,
    peak_limit: float = 0.95,
) -> np.ndarray:
    """Normalize audio RMS loudness while preventing peaks from exceeding peak_limit."""
    arr = np.asarray(audio, dtype=np.float32)
    if len(arr) == 0:
        return arr

    rms = float(np.sqrt(np.mean(np.square(arr))))
    if rms < 1e-8:
        return arr

    scaled = arr * (target_rms / rms)
    peak = float(np.max(np.abs(scaled)))
    if peak > peak_limit:
        scaled = scaled * (peak_limit / peak)
    return scaled.astype(np.float32)
