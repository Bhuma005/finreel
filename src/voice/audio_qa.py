"""Audio QA: narrowband tone detector, LUFS/LRA/TP measurement, clipping check, and render gate."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf

TONE_SHARE_LIMIT_DB = -35.0
VOICE_LUFS_MIN = -17.0
VOICE_LUFS_MAX = -13.0
TRUE_PEAK_LIMIT_DBFS = -1.5


class AudioGateError(ValueError):
    """Raised when synthesized audio fails Phase 4E quality gates."""


@dataclass(frozen=True)
class AudioQAMetrics:
    """Measured spectral, loudness, and clipping metrics for an audio stem or mix."""

    path: Path
    duration_s: float
    sample_rate: int
    lufs: float
    lra: float
    true_peak_dbfs: float
    tone_band_share_db: float
    strongest_peak_hz: float
    strongest_peak_prominence_db: float
    clipping_count: int


def analyze_narrowband_tone(
    wav_path: Path | str,
    band_hz: tuple[float, float] = (7700.0, 7900.0),
    min_peak_hz: float = 500.0,
) -> tuple[float, float, float, int]:
    """Return (band_share_db, strongest_peak_hz, peak_prominence_db, clipping_count)."""
    audio, sr = sf.read(str(wav_path), dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if len(audio) == 0:
        return -120.0, 0.0, 0.0, 0

    clipping_count = int(np.sum(np.abs(audio) >= 0.999))
    nfft = min(4096, max(512, 1 << (len(audio).bit_length() - 1)))
    win = np.hanning(nfft)
    hop = max(1, nfft // 2)
    psd = np.zeros(nfft // 2 + 1, dtype=np.float64)
    count = 0
    for start in range(0, max(1, len(audio) - nfft + 1), hop):
        seg = audio[start : start + nfft]
        if len(seg) < nfft:
            seg = np.pad(seg, (0, nfft - len(seg)))
        spec = np.abs(np.fft.rfft(seg * win)) ** 2
        psd += spec
        count += 1
    psd /= max(1, count)

    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    total_e = float(np.sum(psd)) + 1e-20
    band_mask = (freqs >= band_hz[0]) & (freqs <= band_hz[1])
    band_e = float(np.sum(psd[band_mask])) if np.any(band_mask) else 0.0
    band_share_db = float(10.0 * np.log10((band_e + 1e-20) / total_e))

    hi_mask = freqs >= min_peak_hz
    if np.any(hi_mask):
        hi_freqs = freqs[hi_mask]
        hi_psd = psd[hi_mask]
        pk_idx = int(np.argmax(hi_psd))
        strongest_peak_hz = float(hi_freqs[pk_idx])
        med = float(np.median(hi_psd)) + 1e-20
        peak_prominence_db = float(10.0 * np.log10(float(hi_psd[pk_idx]) / med))
    else:
        strongest_peak_hz = 0.0
        peak_prominence_db = 0.0

    return round(band_share_db, 2), round(strongest_peak_hz, 1), round(peak_prominence_db, 2), clipping_count


def measure_loudness_ffmpeg(wav_path: Path | str) -> dict[str, float]:
    """Measure integrated LUFS, LRA, and true peak (dBFS) via ffmpeg loudnorm."""
    res = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(wav_path),
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    stderr = res.stderr
    js = stderr.rfind("{")
    je = stderr.rfind("}") + 1
    if js == -1 or je <= js:
        return {"lufs": -70.0, "lra": 0.0, "true_peak_dbfs": -70.0}
    try:
        data: dict[str, Any] = json.loads(stderr[js:je])
    except json.JSONDecodeError:
        return {"lufs": -70.0, "lra": 0.0, "true_peak_dbfs": -70.0}

    def _safe_float(val: Any, default: float) -> float:
        try:
            f = float(val)
            return default if (np.isnan(f) or np.isinf(f)) else f
        except (TypeError, ValueError):
            return default

    return {
        "lufs": _safe_float(data.get("input_i"), -70.0),
        "lra": _safe_float(data.get("input_lra"), 0.0),
        "true_peak_dbfs": _safe_float(data.get("input_tp"), -70.0),
    }


def measure_audio_qa(wav_path: Path | str) -> AudioQAMetrics:
    """Compute complete QA metrics for a WAV or audio file."""
    p = Path(wav_path)
    info = sf.info(str(p))
    band_share, pk_hz, pk_prom, clips = analyze_narrowband_tone(p)
    loud = measure_loudness_ffmpeg(p)
    return AudioQAMetrics(
        path=p,
        duration_s=round(info.frames / info.samplerate, 3),
        sample_rate=info.samplerate,
        lufs=round(loud["lufs"], 2),
        lra=round(loud["lra"], 2),
        true_peak_dbfs=round(loud["true_peak_dbfs"], 2),
        tone_band_share_db=band_share,
        strongest_peak_hz=pk_hz,
        strongest_peak_prominence_db=pk_prom,
        clipping_count=clips,
    )


def enforce_audio_gate(metrics: AudioQAMetrics, *, is_voice_stem: bool = True) -> None:
    """Fail the render if tone share > -35 dB, voice LUFS outside [-17, -13], or TP > -1.5 dBFS."""
    errors: list[str] = []
    if metrics.tone_band_share_db > TONE_SHARE_LIMIT_DB:
        errors.append(
            f"7.7-7.9 kHz tone share {metrics.tone_band_share_db:.1f} dB exceeds {TONE_SHARE_LIMIT_DB:.1f} dB "
            f"(peak {metrics.strongest_peak_hz:.1f} Hz)"
        )
    if is_voice_stem and not (VOICE_LUFS_MIN <= metrics.lufs <= VOICE_LUFS_MAX):
        errors.append(
            f"Voice stem LUFS {metrics.lufs:.2f} outside [{VOICE_LUFS_MIN:.1f}, {VOICE_LUFS_MAX:.1f}]"
        )
    if metrics.true_peak_dbfs > TRUE_PEAK_LIMIT_DBFS:
        errors.append(
            f"True peak {metrics.true_peak_dbfs:.2f} dBFS exceeds {TRUE_PEAK_LIMIT_DBFS:.1f} dBFS"
        )
    if errors:
        raise AudioGateError("Audio render gate failed: " + "; ".join(errors))


def measure_mp4_ebur128(mp4_path: Path | str) -> dict[str, float]:
    """Measure integrated LUFS, LRA, and true peak (dBFS) directly on exported MP4 via ebur128."""
    import re

    res = subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp4_path), "-af", "ebur128=peak=true", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    stderr = res.stderr
    lufs = -70.0
    lra = 0.0
    tp = -70.0
    m_i = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", stderr)
    m_lra = re.findall(r"LRA:\s*(-?\d+(?:\.\d+)?)\s*LU", stderr)
    m_tp = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", stderr)
    if m_i:
        lufs = float(m_i[-1])
    if m_lra:
        lra = float(m_lra[-1])
    if m_tp:
        tp = float(m_tp[-1])
    return {"lufs": round(lufs, 2), "lra": round(lra, 2), "true_peak_dbfs": round(tp, 2)}
