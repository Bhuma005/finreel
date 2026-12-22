"""VoiceEngine interface and implementations (IndicF5 + Azure stub)."""

from __future__ import annotations

import os
import re
from decimal import Decimal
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


class VoiceEngine(ABC):
    """Abstract interface for text-to-speech engines."""

    @abstractmethod
    def synthesize(self, text: str, out_path: Path | str) -> float:
        """Synthesize `text` to `out_path` and return audio duration in seconds."""


def normalize_finance_narration(text: str) -> str:
    """Expand rupee amounts and percentages before TTS; keep displayed captions unchanged."""
    from num2words import num2words

    def words(raw: str) -> str:
        value = Decimal(raw.replace(',', ''))
        number = int(value) if value == value.to_integral_value() else value
        return num2words(number, lang='en_IN').replace(',', '')

    text = re.sub(r'₹\s*(\d(?:[\d,]*\d)?(?:\.\d+)?)(?!\w)', lambda m: f'{words(m.group(1))} rupees', text)
    text = re.sub(r'(?<![\w.])(\d(?:[\d,]*\d)?(?:\.\d+)?)\s*%', lambda m: f'{words(m.group(1))} percent', text)
    return text


class KokoroEngine(VoiceEngine):
    """Local English narration using the Apache-2.0 Kokoro-82M model.

    The model is downloaded by the Kokoro package on first use and then runs on
    the local machine.  No API key, credit card, or speech service account is
    involved.  ``am_adam`` is a built-in American English voice, not a clone of
    a real person supplied by the user.
    """

    MODEL_NAME = "Kokoro-82M"
    MODEL_LICENSE = "Apache-2.0"
    MODEL_LICENSE_URL = "https://huggingface.co/hexgrad/Kokoro-82M"
    DEFAULT_VOICE = "am_adam"

    def __init__(
        self,
        voice: str = DEFAULT_VOICE,
        cache_dir: Path | str = "caches/voice_kokoro",
        pause_seconds: float = 0.16,
        max_sentences_per_chunk: int = 2,
        target_rms: float = 0.1,
        speed: float = 1.0,
    ) -> None:
        self.voice = voice or self.DEFAULT_VOICE
        if not self.voice.startswith(("af_", "am_")):
            raise ValueError("Kokoro English voice must start with 'af_' or 'am_'.")
        self.pause_seconds = pause_seconds
        self.max_sentences_per_chunk = max_sentences_per_chunk
        self.target_rms = target_rms
        self.speed = max(0.85, min(1.3, float(speed)))
        self.cache = ChunkAudioCache(cache_dir=cache_dir)
        self._pipeline: object | None = None

    def _get_pipeline(self) -> object:
        if self._pipeline is None:
            try:
                from kokoro import KPipeline
            except ImportError as exc:
                raise RuntimeError("Kokoro is not installed. Run 'uv sync' to install the local voice engine.") from exc
            self._pipeline = KPipeline(lang_code="a")
        return self._pipeline

    def synthesize(self, text: str, out_path: Path | str) -> float:
        chunks = split_into_chunks(normalize_finance_narration(text), max_sentences=self.max_sentences_per_chunk)
        if not chunks:
            raise ValueError("Cannot synthesize empty text.")

        settings = {
            "provider": "kokoro-local",
            "model": self.MODEL_NAME,
            "voice": self.voice,
            "speed": self.speed,
            "sample_rate": EXPECTED_SAMPLE_RATE,
        }
        ref_sig = f"kokoro:{self.MODEL_NAME}:{self.voice}:{self.speed}".encode("utf-8")
        audio_parts: list[np.ndarray] = []
        pipeline = self._get_pipeline()
        for chunk in chunks:
            key = compute_chunk_hash(text=chunk, ref_audio_bytes=ref_sig, ref_text=self.voice, settings=settings)
            cached = self.cache.get(key)
            if cached is not None:
                audio_parts.append(cached)
                continue

            generated = pipeline(chunk, voice=self.voice, speed=self.speed, split_pattern=r"\n+")
            rendered: list[np.ndarray] = []
            for result in generated:
                audio = getattr(result, "audio", result[2] if isinstance(result, tuple) else None)
                if audio is None:
                    continue
                if hasattr(audio, "detach"):
                    audio = audio.detach().cpu().numpy()
                rendered.append(np.asarray(audio, dtype=np.float32))
            if not rendered:
                raise RuntimeError("Kokoro produced no audio for narration text.")
            arr = np.concatenate(rendered).astype(np.float32)
            self.cache.put(key, arr, sample_rate=EXPECTED_SAMPLE_RATE)
            audio_parts.append(arr)

        combined = join_chunks_with_pauses(audio_parts, sample_rate=EXPECTED_SAMPLE_RATE, pause_seconds=self.pause_seconds)
        normalized = normalize_loudness(combined, target_rms=self.target_rms)
        out = Path(out_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(out), normalized, samplerate=EXPECTED_SAMPLE_RATE)
        return float(len(normalized)) / float(EXPECTED_SAMPLE_RATE)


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
    """Azure AI Speech neural TTS engine (default: en-US-DerekMultilingualNeural)."""

    DEFAULT_VOICE = "en-US-DerekMultilingualNeural"

    def __init__(
        self,
        api_key: str | None = None,
        region: str | None = None,
        voice: str = DEFAULT_VOICE,
        cache_dir: Path | str = "caches/voice_azure",
        pause_seconds: float = 0.16,
        max_sentences_per_chunk: int = 2,
        target_rms: float = 0.1,
        speed: float = 1.0,
    ) -> None:
        self.api_key = (api_key or os.environ.get("AZURE_SPEECH_KEY", "")).strip()
        self.region = (region or os.environ.get("AZURE_SPEECH_REGION", "eastus")).strip() or "eastus"
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", self.region):
            raise ValueError("AZURE_SPEECH_REGION must be an Azure region name, such as 'eastus'.")
        if not self.api_key:
            raise ValueError("AZURE_SPEECH_KEY is not set. Add it in Settings or .env.")
        self.voice = voice or self.DEFAULT_VOICE
        self.pause_seconds = pause_seconds
        self.max_sentences_per_chunk = max_sentences_per_chunk
        self.target_rms = target_rms
        self.speed = max(0.5, min(2.0, float(speed)))
        self.cache = ChunkAudioCache(cache_dir=cache_dir)

    def synthesize(self, text: str, out_path: Path | str) -> float:
        import io
        from xml.sax.saxutils import escape
        import httpx
        from src.app.safety import redact_secrets

        chunks = split_into_chunks(text, max_sentences=self.max_sentences_per_chunk)
        if not chunks:
            raise ValueError("Cannot synthesize empty text.")

        settings = {
            "provider": "azure",
            "voice": self.voice,
            "region": self.region,
            "sample_rate": EXPECTED_SAMPLE_RATE,
            "speed": self.speed,
        }
        ref_sig = f"azure:{self.voice}:{self.region}".encode("utf-8")
        endpoint = f"https://{self.region}.tts.speech.microsoft.com/cognitiveservices/v1"
        headers = {
            "Ocp-Apim-Subscription-Key": self.api_key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
            "User-Agent": "FinReelLocalStudio/1.0",
        }

        audio_parts: list[np.ndarray] = []
        with httpx.Client(timeout=30.0) as client:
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

                ssml = (
                    f"<speak version='1.0' xml:lang='en-US'>"
                    f"<voice name='{escape(self.voice)}'><prosody rate='{(self.speed - 1.0):+.0%}'>"
                    f"{escape(chunk)}</prosody></voice>"
                    f"</speak>"
                )
                try:
                    resp = client.post(endpoint, headers=headers, content=ssml.encode("utf-8"))
                except Exception as exc:
                    raise RuntimeError(f"Azure Speech request failed: {redact_secrets(str(exc))}") from exc
                if resp.status_code != 200:
                    raise RuntimeError(
                        f"Azure Speech error HTTP {resp.status_code}: {redact_secrets(resp.text[:240])}"
                    )
                arr, sr = sf.read(io.BytesIO(resp.content), dtype="float32")
                if arr.ndim > 1:
                    arr = np.mean(arr, axis=1).astype(np.float32)
                if sr != EXPECTED_SAMPLE_RATE:
                    raise RuntimeError(f"Unexpected Azure WAV sample rate {sr} (expected {EXPECTED_SAMPLE_RATE}).")
                arr_f32 = np.asarray(arr, dtype=np.float32)
                self.cache.put(key, arr_f32, sample_rate=EXPECTED_SAMPLE_RATE)
                audio_parts.append(arr_f32)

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
