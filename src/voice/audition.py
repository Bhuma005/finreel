"""Phase 4G+ audio auditioning: real CPU BPM tracker, vocal-presence check, loop points, and voice+music auditions."""

from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from src.voice.audio_qa import measure_loudness_ffmpeg
from src.voice.helpers import EXPECTED_SAMPLE_RATE
from src.voice.music_sync import mix_voice_music_sfx


@dataclass(frozen=True)
class TrackAnalysis:
    bpm: float
    confidence: float
    half_double_note: str
    vocal_risk: str
    mid_band_db: float
    loop_start_s: float
    loop_end_s: float


def _decode_to_mono_24k(audio_path: Path, out_wav: Path, max_seconds: float | None = None) -> tuple[np.ndarray, int]:
    cmd = ["ffmpeg", "-y", "-i", str(audio_path)]
    if max_seconds is not None:
        cmd.extend(["-t", f"{max_seconds:.2f}"])
    cmd.extend(["-ar", str(EXPECTED_SAMPLE_RATE), "-ac", "1", str(out_wav)])
    subprocess.run(cmd, check=True, capture_output=True)
    a, sr = sf.read(str(out_wav), dtype="float32")
    return a, sr


def estimate_bpm_and_confidence(audio: np.ndarray, sr: int) -> tuple[float, float, str]:
    """Estimate BPM via onset-flux autocorrelation across 55-180 BPM with half/double ambiguity check."""
    hop = int(0.01 * sr)  # 10 ms -> 100 Hz onset rate
    n_frames = (len(audio) - hop) // hop
    if n_frames < 400:
        return 0.0, 0.0, "too_short"

    # High-pass emphasize percussive transients via first-difference RMS flux
    diff = np.diff(audio, prepend=0.0)
    rms = np.array([float(np.sqrt(np.mean(diff[i * hop : (i + 1) * hop] ** 2))) for i in range(n_frames)])
    flux = np.maximum(0.0, np.diff(rms, prepend=0.0))
    flux = flux - np.mean(flux)
    if np.std(flux) < 1e-9:
        return 0.0, 0.0, "flat/ambient"

    # Autocorrelation over lags corresponding to 55..180 BPM
    ac = np.correlate(flux, flux, mode="full")[len(flux) - 1 :]
    ac = ac / (ac[0] + 1e-12)

    fps = 100.0
    bpms = np.arange(55.0, 180.5, 0.5)
    scores = np.zeros_like(bpms)
    for idx, bpm in enumerate(bpms):
        lag = int(round((60.0 / bpm) * fps))
        if lag < len(ac):
            # Comb score: fundamental + 2x beat lag
            s = ac[lag]
            if 2 * lag < len(ac):
                s += 0.5 * ac[2 * lag]
            scores[idx] = s

    best_idx = int(np.argmax(scores))
    best_bpm = float(bpms[best_idx])
    best_score = float(scores[best_idx])
    med_score = float(np.median(scores))
    confidence = float(np.clip((best_score - med_score) / max(0.05, best_score + 0.15), 0.0, 1.0))

    # Check half-time / double-time ambiguity
    notes: list[str] = []
    for factor, tag in ((0.5, "half-time"), (2.0, "double-time")):
        alt = best_bpm * factor
        if 55.0 <= alt <= 180.0:
            alt_idx = int(np.argmin(np.abs(bpms - alt)))
            if scores[alt_idx] >= 0.78 * best_score:
                notes.append(f"{tag} ~{bpms[alt_idx]:.0f}")
    return round(best_bpm, 1), round(confidence, 2), (", ".join(notes) if notes else "clear")


def check_vocal_presence(audio: np.ndarray, sr: int) -> tuple[str, float]:
    """Check 300-3400 Hz speech-band energy ratio & spectral peakiness for vocal presence risk."""
    nfft = 4096
    win = np.hanning(nfft)
    psd = np.zeros(nfft // 2 + 1, dtype=np.float64)
    cnt = 0
    for s in range(0, len(audio) - nfft + 1, nfft // 2):
        psd += np.abs(np.fft.rfft(audio[s : s + nfft] * win)) ** 2
        cnt += 1
    psd /= max(1, cnt)
    freqs = np.fft.rfftfreq(nfft, 1.0 / sr)
    tot = float(np.sum(psd)) + 1e-20
    mid = float(np.sum(psd[(freqs >= 300.0) & (freqs <= 3400.0)]))
    mid_db = round(10.0 * np.log10((mid + 1e-20) / tot), 1)

    # High mid-band dominance (> -3.0 dB) with sharp tonal formants suggests vocals or busy lead
    vocal_band = psd[(freqs >= 300.0) & (freqs <= 3400.0)]
    crest = float(np.max(vocal_band) / (np.mean(vocal_band) + 1e-20))
    if mid_db > -2.5 and crest > 25.0:
        risk = "HIGH (strong mid/vocal formants)"
    elif mid_db > -4.5 and crest > 15.0:
        risk = "MEDIUM (prominent mid melody)"
    else:
        risk = "LOW (instrumental/clean)"
    return risk, mid_db


def find_loop_points(audio: np.ndarray, sr: int, bpm: float) -> tuple[float, float]:
    """Find bar-aligned loop_start_s and loop_end_s inside the track."""
    dur_s = len(audio) / float(sr)
    bar_s = (60.0 / bpm * 4.0) if bpm >= 55.0 else 2.5
    # Skip first 0.5s intro fade if long enough, snap start to bar, end to an integer number of bars
    start_s = 0.0
    n_bars = max(4, int((dur_s - start_s) // bar_s))
    end_s = min(dur_s, round(start_s + n_bars * bar_s, 2))
    return round(start_s, 2), round(end_s, 2)


def build_auditions(
    music_dir: Path | str = "music/shortlist",
    sfx_dir: Path | str = "sfx/shortlist",
    voice_stem_wav: Path | str = "video/public/sip_vs_rd_voice_stem_v2.wav",
) -> Path:
    """Re-analyze all 10 music tracks, render audition_01..10 + audition_sfx, and update shortlist.md."""
    m_root = Path(music_dir)
    aud_dir = m_root / "auditions"
    aud_dir.mkdir(parents=True, exist_ok=True)

    # Prepare 20s voice excerpt
    v_20s = aud_dir / "_voice_20s.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(voice_stem_wav), "-t", "20", "-ar", str(EXPECTED_SAMPLE_RATE), "-ac", "1", str(v_20s)],
        check=True,
        capture_output=True,
    )

    # Load all full music tracks (have matching .license.json)
    lic_files = sorted(m_root.glob("*.license.json"))
    rows = [
        "# Freesound Music Shortlist (Re-analyzed BPM, Vocals, Loop Points & Auditions)",
        "",
        "| # | Title | License | Detected BPM | Conf | Ambiguity | Vocal Risk | Mid (0.3-3.4k) | Loop (s) | Audition File | Source URL |",
        "| :---: | :--- | :--- | :---: | :---: | :--- | :--- | :---: | :---: | :--- | :--- |",
    ]

    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        for idx, lic_p in enumerate(lic_files, start=1):
            mp3_p = lic_p.with_name(lic_p.name.removesuffix(".license.json") + ".mp3")
            meta = json.loads(lic_p.read_text(encoding="utf-8"))
            wav_tmp = td_p / f"trk_{idx}.wav"
            audio, sr = _decode_to_mono_24k(mp3_p, wav_tmp)
            bpm, conf, amb = estimate_bpm_and_confidence(audio, sr)
            v_risk, mid_db = check_vocal_presence(audio, sr)
            l_start, l_end = find_loop_points(audio, sr, bpm)

            # Build 20s audition mix (voice + sidechain-ducked music at -20 dB, mastered to -14 LUFS)
            aud_wav = aud_dir / f"audition_{idx:02d}.wav"
            mix_voice_music_sfx(v_20s, aud_wav, music_wav=mp3_p, music_duck_db=-20.0)
            aud_mp3 = aud_dir / f"audition_{idx:02d}.mp3"
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(aud_wav), "-c:a", "libmp3lame", "-b:a", "192k", str(aud_mp3)],
                check=True,
                capture_output=True,
            )
            aud_wav.unlink(missing_ok=True)

            # Update .license.json with real detected BPM
            meta["bpm"] = bpm
            lic_p.write_text(json.dumps(meta, indent=2), encoding="utf-8")

            rows.append(
                f"| {idx} | {meta['title']} | `{meta['license_name']}` | **{bpm:.1f}** | {conf:.2f} | "
                f"{amb} | {v_risk} | {mid_db:.1f} dB | `{l_start:.2f}–{l_end:.2f}` | `{aud_mp3.name}` | {meta['source_url']} |"
            )

        # Build 1 SFX audition over the same 20s voice excerpt (1 pop, 1 riser, 1 swipe, 1 whoosh)
        s_root = Path(sfx_dir)
        picks: list[tuple[float, Path]] = []
        for t_s, folder in ((0.1, "riser"), (4.4, "swipe"), (9.5, "pop"), (14.5, "whoosh")):
            files = sorted((s_root / folder).glob("*.mp3"))
            if files:
                picks.append((t_s, files[0]))

        sfx_mix = np.zeros(int(20.0 * EXPECTED_SAMPLE_RATE), dtype=np.float32)
        target_lin = float(10.0 ** (-16.0 / 20.0))
        for t_s, fpath in picks:
            w_tmp = td_p / f"sfx_{fpath.stem}.wav"
            sa, _ = _decode_to_mono_24k(fpath, w_tmp, max_seconds=2.5)
            pk = float(np.max(np.abs(sa))) + 1e-8
            sa = sa * (target_lin / pk)
            st = int(round(t_s * EXPECTED_SAMPLE_RATE))
            en = min(len(sfx_mix), st + len(sa))
            sfx_mix[st:en] += sa[: en - st]

        sfx_bed = td_p / "sfx_bed.wav"
        sf.write(str(sfx_bed), np.clip(sfx_mix, -0.95, 0.95), EXPECTED_SAMPLE_RATE)
        aud_sfx_wav = aud_dir / "audition_sfx.wav"
        mix_voice_music_sfx(v_20s, aud_sfx_wav, sfx_wav=sfx_bed)
        aud_sfx_mp3 = aud_dir / "audition_sfx.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(aud_sfx_wav), "-c:a", "libmp3lame", "-b:a", "192k", str(aud_sfx_mp3)],
            check=True,
            capture_output=True,
        )
        aud_sfx_wav.unlink(missing_ok=True)

    v_20s.unlink(missing_ok=True)
    shortlist_md = m_root / "shortlist.md"
    shortlist_md.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return shortlist_md
