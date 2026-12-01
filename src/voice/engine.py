"""VoiceEngine interface and implementations (IndicF5 + Azure stub)."""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np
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


_DLL_DIR_HANDLES: list[object] = []


def _register_windows_ffmpeg_dlls() -> None:
    """Ensure FFmpeg shared DLLs (needed by torchcodec on Windows) are on DLL search path."""
    if os.name != "nt" or not hasattr(os, "add_dll_directory"):
        return

    candidates: list[Path] = [Path(p) for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    winget_pkgs = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if winget_pkgs.is_dir():
        for pkg in winget_pkgs.glob("Gyan.FFmpeg.Shared*"):
            candidates.extend(pkg.glob("*/bin"))

    seen: set[Path] = set()
    for directory in candidates:
        if directory in seen or not directory.is_dir():
            continue
        seen.add(directory)
        if any(directory.glob("avcodec-*.dll")):
            _DLL_DIR_HANDLES.append(os.add_dll_directory(str(directory)))
            os.environ["PATH"] = str(directory) + os.pathsep + os.environ.get("PATH", "")


class VoiceEngine(ABC):
    """Abstract interface for text-to-speech engines."""

    @abstractmethod
    def synthesize(self, text: str, out_path: Path | str) -> float:
        """Synthesize `text` to `out_path` and return audio duration in seconds."""


class IndicF5Engine(VoiceEngine):
    """CPU-only IndicF5 voice cloning engine with chunking and disk caching."""

    REPO_ID = "ai4bharat/IndicF5"

    def __init__(
        self,
        voice_dir: Path | str = "voice/default",
        cache_dir: Path | str = "caches/voice",
        pause_seconds: float = 0.22,
        max_sentences_per_chunk: int = 2,
        target_rms: float = 0.1,
    ) -> None:
        self.voice_dir = Path(voice_dir)
        self.ref_wav_path = self.voice_dir / "ref.wav"
        self.ref_txt_path = self.voice_dir / "ref.txt"

        validate_reference_clip(self.ref_wav_path, self.ref_txt_path)
        self.ref_text = self.ref_txt_path.read_text(encoding="utf-8").strip()
        self.ref_audio_bytes = self.ref_wav_path.read_bytes()

        self.pause_seconds = pause_seconds
        self.max_sentences_per_chunk = max_sentences_per_chunk
        self.target_rms = target_rms
        self.cache = ChunkAudioCache(cache_dir=cache_dir)

        _register_windows_ffmpeg_dlls()
        from transformers import AutoModel

        self.model = AutoModel.from_pretrained(self.REPO_ID, trust_remote_code=True)

    def synthesize(self, text: str, out_path: Path | str) -> float:
        chunks = split_into_chunks(text, max_sentences=self.max_sentences_per_chunk)
        if not chunks:
            raise ValueError("Cannot synthesize empty text.")

        settings = {
            "repo_id": self.REPO_ID,
            "sample_rate": EXPECTED_SAMPLE_RATE,
        }

        audio_parts: list[np.ndarray] = []
        for chunk in chunks:
            key = compute_chunk_hash(
                text=chunk,
                ref_audio_bytes=self.ref_audio_bytes,
                ref_text=self.ref_text,
                settings=settings,
            )
            cached = self.cache.get(key)
            if cached is not None:
                audio_parts.append(cached)
                continue

            raw_audio = self.model(
                chunk,
                ref_audio_path=str(self.ref_wav_path),
                ref_text=self.ref_text,
            )
            arr = np.asarray(raw_audio)
            if arr.dtype == np.int16:
                arr = arr.astype(np.float32) / 32768.0
            else:
                arr = arr.astype(np.float32)

            self.cache.put(key, arr, sample_rate=EXPECTED_SAMPLE_RATE)
            audio_parts.append(arr)

        combined = join_chunks_with_pauses(
            audio_parts,
            sample_rate=EXPECTED_SAMPLE_RATE,
            pause_seconds=self.pause_seconds,
        )
        normalized = normalize_loudness(combined, target_rms=self.target_rms)

        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), normalized, samplerate=EXPECTED_SAMPLE_RATE)
        return float(len(normalized)) / float(EXPECTED_SAMPLE_RATE)


class IndicTinyTtsEngine(VoiceEngine):
    """Fast CPU-only Telugu TTS engine using sulabhkatiyar/indic-tiny-tts-telugu (male/female)."""

    REPO_ID = "sulabhkatiyar/indic-tiny-tts-telugu"

    def __init__(
        self,
        model_dir: Path | str = "models/indic-tiny-tts-telugu",
        cache_dir: Path | str = "caches/voice_tiny",
        voice: str = "male",
        speed: float = 1.0,
        seed: int = 0,
        pause_seconds: float = 0.20,
        max_sentences_per_chunk: int = 1,
        target_rms: float = 0.1,
    ) -> None:
        import sys

        self.model_dir = Path(model_dir)
        if not self.model_dir.is_dir():
            from huggingface_hub import snapshot_download

            snapshot_download(
                self.REPO_ID,
                local_dir=str(self.model_dir),
                ignore_patterns=["onnx/*", "samples/*"],
            )

        if str(self.model_dir) not in sys.path:
            sys.path.insert(0, str(self.model_dir))
        from indic_tiny_tts import TinyTTS

        self.tts = TinyTTS.from_pretrained(str(self.model_dir), device="cpu")
        self.voice = voice
        self.speed = speed
        self.seed = seed
        self.pause_seconds = pause_seconds
        self.max_sentences_per_chunk = max_sentences_per_chunk
        self.target_rms = target_rms
        self.cache = ChunkAudioCache(cache_dir=cache_dir)

    def synthesize(self, text: str, out_path: Path | str) -> float:
        chunks = split_into_chunks(text, max_sentences=self.max_sentences_per_chunk)
        if not chunks:
            raise ValueError("Cannot synthesize empty text.")

        settings = {
            "repo_id": self.REPO_ID,
            "voice": self.voice,
            "speed": self.speed,
            "seed": self.seed,
            "sample_rate": EXPECTED_SAMPLE_RATE,
        }
        ref_sig = f"{self.REPO_ID}:{self.voice}:{self.speed}:{self.seed}".encode("utf-8")

        audio_parts: list[np.ndarray] = []
        for chunk in chunks:
            key = compute_chunk_hash(
                text=chunk,
                ref_audio_bytes=ref_sig,
                ref_text=self.voice,
                settings=settings,
            )
            cached = self.cache.get(key)
            if cached is not None:
                audio_parts.append(cached)
                continue

            arr = np.asarray(
                self.tts.synthesize(chunk, voice=self.voice, speed=self.speed, seed=self.seed),
                dtype=np.float32,
            )
            self.cache.put(key, arr, sample_rate=EXPECTED_SAMPLE_RATE)
            audio_parts.append(arr)

        combined = join_chunks_with_pauses(
            audio_parts,
            sample_rate=EXPECTED_SAMPLE_RATE,
            pause_seconds=self.pause_seconds,
        )
        normalized = normalize_loudness(combined, target_rms=self.target_rms)

        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), normalized, samplerate=EXPECTED_SAMPLE_RATE)
        return float(len(normalized)) / float(EXPECTED_SAMPLE_RATE)


class AzureEngine(VoiceEngine):
    """Stub for future Azure Speech fallback behind the same VoiceEngine interface."""

    def synthesize(self, text: str, out_path: Path | str) -> float:
        raise NotImplementedError(
            "AzureEngine is a Phase 1 stub. Use IndicF5Engine or implement Azure Speech later."
        )
