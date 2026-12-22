"""Subtle procedural SFX generator and event scheduler (never masks speech)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from src.voice.helpers import EXPECTED_SAMPLE_RATE

logger = logging.getLogger(__name__)

MIN_SFX_GAP_S = 1.5
SFX_HEADROOM_BELOW_VOICE_DB = 14.0  # >= 12 dB below voice peaks


@dataclass(frozen=True)
class SfxEvent:
    """Scheduled sound effect placement."""

    time_s: float
    kind: str  # whoosh | swipe | tick | pop | riser | sting
    peak_dbfs: float
    wav_path: Path
    source: str = "procedural"


def _gen_whoosh(sr: int = EXPECTED_SAMPLE_RATE, dur_s: float = 0.35) -> np.ndarray:
    rng = np.random.default_rng(42)
    n = int(round(sr * dur_s))
    noise = rng.standard_normal(n).astype(np.float32)
    # Simple moving-average low-pass sweep + bell envelope
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)
    env = np.maximum(0.0, np.sin(np.pi * t)) ** 1.8
    kernel = np.ones(16, dtype=np.float32) / 16.0
    smooth = np.convolve(noise, kernel, mode="same")
    out = smooth * env
    pk = float(np.max(np.abs(out))) + 1e-8
    return (out / pk * 0.14).astype(np.float32)


def _gen_tick(sr: int = EXPECTED_SAMPLE_RATE, dur_s: float = 0.045) -> np.ndarray:
    n = int(round(sr * dur_s))
    t = np.linspace(0.0, dur_s, n, dtype=np.float32)
    env = np.exp(-t * 95.0)
    tone = np.sin(2.0 * np.pi * 1250.0 * t) * 0.6 + np.sin(2.0 * np.pi * 2400.0 * t) * 0.4
    out = tone * env
    pk = float(np.max(np.abs(out))) + 1e-8
    return (out / pk * 0.12).astype(np.float32)


def _gen_swipe(sr: int = EXPECTED_SAMPLE_RATE, dur_s: float = 0.18) -> np.ndarray:
    """A short original noise sweep for wipes when no library asset is available."""
    rng = np.random.default_rng(73)
    n = int(round(sr * dur_s))
    noise = rng.standard_normal(n).astype(np.float32)
    smooth = np.convolve(noise, np.ones(8, dtype=np.float32) / 8.0, mode='same')
    envelope = np.sin(np.linspace(0.0, np.pi, n, dtype=np.float32)) ** 2
    result = smooth * envelope
    return (result / (float(np.max(np.abs(result))) + 1e-8) * 0.12).astype(np.float32)


def _gen_pop(sr: int = EXPECTED_SAMPLE_RATE, dur_s: float = 0.08) -> np.ndarray:
    n = int(round(sr * dur_s))
    t = np.linspace(0.0, dur_s, n, dtype=np.float32)
    freq = 620.0 * np.exp(-t * 14.0) + 180.0
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    env = np.exp(-t * 42.0) * (1.0 - np.exp(-t * 400.0))
    out = np.sin(phase) * env
    pk = float(np.max(np.abs(out))) + 1e-8
    return (out / pk * 0.13).astype(np.float32)


def _gen_riser(sr: int = EXPECTED_SAMPLE_RATE, dur_s: float = 0.55) -> np.ndarray:
    n = int(round(sr * dur_s))
    t = np.linspace(0.0, dur_s, n, dtype=np.float32)
    freq = 220.0 + 440.0 * (t / dur_s) ** 2
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    env = (t / dur_s) ** 1.6 * np.exp(-np.maximum(0.0, t - dur_s * 0.85) * 35.0)
    out = np.sin(phase) * env
    pk = float(np.max(np.abs(out))) + 1e-8
    return (out / pk * 0.14).astype(np.float32)


def _gen_sting(sr: int = EXPECTED_SAMPLE_RATE, dur_s: float = 0.85) -> np.ndarray:
    n = int(round(sr * dur_s))
    t = np.linspace(0.0, dur_s, n, dtype=np.float32)
    env = (1.0 - np.exp(-t * 60.0)) * np.exp(-t * 4.5)
    chord = (
        0.5 * np.sin(2.0 * np.pi * 523.25 * t)
        + 0.35 * np.sin(2.0 * np.pi * 659.25 * t)
        + 0.25 * np.sin(2.0 * np.pi * 783.99 * t)
    )
    out = chord * env
    pk = float(np.max(np.abs(out))) + 1e-8
    return (out / pk * 0.15).astype(np.float32)


def ensure_procedural_sfx_cache(cache_dir: Path | str = "caches/sfx") -> dict[str, Path]:
    """Generate procedural SFX WAVs + self-authored license.json metadata."""
    out = Path(cache_dir)
    out.mkdir(parents=True, exist_ok=True)
    gens = {
        "whoosh": _gen_whoosh,
        "swipe": _gen_swipe,
        "tick": _gen_tick,
        "pop": _gen_pop,
        "riser": _gen_riser,
        "sting": _gen_sting,
    }
    paths: dict[str, Path] = {}
    for name, fn in gens.items():
        wav_p = out / f"{name}.wav"
        lic_p = wav_p.with_suffix(".license.json")
        if not wav_p.is_file():
            sf.write(str(wav_p), fn(), EXPECTED_SAMPLE_RATE)
        if not lic_p.is_file():
            lic_p.write_text(
                json.dumps(
                    {
                        "title": f"FinReel procedural {name}",
                        "artist": "FinReel (generated in code)",
                        "source_url": "local://caches/sfx",
                        "license_name": "Self-generated (CC0-1.0)",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "attribution_required": False,
                        "attribution_text": "",
                        "platforms_allowed": ["youtube", "instagram"],
                        "downloaded_on": "2026-11-29",
                        "bpm": 0,
                        "mood": "neutral",
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        paths[name] = wav_p
    return paths


def _load_audio_mono(path: Path, sample_rate: int = EXPECTED_SAMPLE_RATE) -> np.ndarray:
    """Load WAV/MP3 as mono float32 at sample_rate."""
    if path.suffix.lower() == ".wav":
        clip, sr = sf.read(str(path), dtype="float32")
        if clip.ndim > 1:
            clip = clip.mean(axis=1)
        if sr == sample_rate:
            return clip
    import subprocess
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        tmp_wav = Path(td) / "sfx.wav"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(path),
                "-ac",
                "1",
                "-ar",
                str(sample_rate),
                str(tmp_wav),
            ],
            check=True,
            capture_output=True,
        )
        clip, _ = sf.read(str(tmp_wav), dtype="float32")
        return clip


def select_freesound_sfx(
    shortlist_dir: Path | str = "sfx/shortlist",
    sample_rate: int = EXPECTED_SAMPLE_RATE,
) -> dict[str, Path]:
    """Pick the best Freesound whoosh, swipe, pop, and riser by duration (0.25-0.6s preferred) & loudness."""
    root = Path(shortlist_dir)
    chosen: dict[str, Path] = {}
    target_durs = {"whoosh": 0.45, "swipe": 0.34, "pop": 0.30, "riser": 1.60}
    for kind, target_dur in target_durs.items():
        folder = root / kind
        if not folder.is_dir():
            continue
        best_path: Path | None = None
        best_score = -1e9
        for mp3 in sorted(folder.glob("*.mp3")):
            try:
                clip = _load_audio_mono(mp3, sample_rate=sample_rate)
            except Exception as exc:
                logger.warning("Skipping unreadable SFX %s: %s", mp3.name, exc)
                continue
            dur = len(clip) / float(sample_rate)
            rms_db = 20.0 * float(np.log10(np.sqrt(np.mean(clip ** 2)) + 1e-8))
            score = -abs(dur - target_dur) * 10.0 + max(-40.0, rms_db) * 0.25
            if score > best_score:
                best_score = score
                best_path = mp3
        if best_path is not None:
            chosen[kind] = best_path
    return chosen


def render_sfx_track(
    total_seconds: float,
    beat_events: list[tuple[float, str]],
    voice_peak_dbfs: float,
    out_wav_path: Path | str,
    sfx_dir: Path | str = "caches/sfx",
    shortlist_dir: Path | str = "sfx/shortlist",
    sample_rate: int = EXPECTED_SAMPLE_RATE,
) -> tuple[Path, list[SfxEvent]]:
    """Place SFX events with >= 1.5s spacing, peak aligned to event timestamp, <= (voice_peak - 14 dB)."""
    sfx_paths = ensure_procedural_sfx_cache(sfx_dir)
    freesound_paths = select_freesound_sfx(shortlist_dir, sample_rate=sample_rate)
    # Use Freesound for whoosh, swipe, pop, riser; keep procedural tick & sting
    resolved: dict[str, tuple[Path, str]] = {
        k: (p, "procedural") for k, p in sfx_paths.items()
    }
    for k, p in freesound_paths.items():
        resolved[k] = (p, "Freesound")

    n_total = int(round(total_seconds * sample_rate))
    mix = np.zeros(n_total, dtype=np.float32)

    target_peak_db = min(-16.0, voice_peak_dbfs - SFX_HEADROOM_BELOW_VOICE_DB)
    target_linear = float(10.0 ** (target_peak_db / 20.0))

    placed: list[SfxEvent] = []
    last_t = -999.0
    for t_s, kind in sorted(beat_events, key=lambda x: x[0]):
        if kind not in resolved:
            continue
        if t_s - last_t < MIN_SFX_GAP_S:
            continue
        if t_s < 0.0 or t_s >= total_seconds - 0.05:
            continue
        src_path, src_label = resolved[kind]
        clip = _load_audio_mono(src_path, sample_rate=sample_rate)
        if len(clip) == 0:
            continue
        peak_idx = int(np.argmax(np.abs(clip)))
        pk = float(np.abs(clip[peak_idx])) + 1e-8
        scaled = clip * (target_linear / pk)

        # Align SFX peak with transition midpoint t_s
        target_idx = int(round(t_s * sample_rate))
        start_i = target_idx - peak_idx
        clip_offset = 0
        if start_i < 0:
            clip_offset = -start_i
            start_i = 0
        end_i = min(n_total, start_i + (len(scaled) - clip_offset))
        if end_i > start_i:
            mix[start_i:end_i] += scaled[clip_offset : clip_offset + (end_i - start_i)]
            actual_start_s = round(start_i / float(sample_rate), 3)
            placed.append(
                SfxEvent(
                    time_s=actual_start_s,
                    kind=kind,
                    peak_dbfs=round(target_peak_db, 1),
                    wav_path=src_path,
                    source=src_label,
                )
            )
            last_t = t_s

    out_p = Path(out_wav_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out_p), np.clip(mix, -0.95, 0.95), sample_rate)
    return out_p, placed
