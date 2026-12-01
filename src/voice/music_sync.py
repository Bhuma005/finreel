"""CPU beat grid tracker, pause-only cut snapping, music bed builder, and sidechain ducking."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

from src.voice.helpers import EXPECTED_SAMPLE_RATE


@dataclass(frozen=True)
class BeatSnapResult:
    """Cut snapping result showing pause adjustments and offset from nearest beat."""

    cut_times_s: list[float]
    offsets_s: list[float]
    pause_deltas_s: list[float]


def detect_beat_grid(wav_path: Path | str, bpm_hint: float = 96.0) -> list[float]:
    """CPU-only onset-strength beat grid estimator returning beat timestamps in seconds."""
    import tempfile
    p = Path(wav_path)
    if p.suffix.lower() != ".wav":
        with tempfile.TemporaryDirectory() as td:
            tmp_w = Path(td) / "track.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(p), "-ar", str(EXPECTED_SAMPLE_RATE), "-ac", "1", str(tmp_w)],
                check=True, capture_output=True,
            )
            audio, sr = sf.read(str(tmp_w), dtype="float32")
    else:
        audio, sr = sf.read(str(p), dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    dur_s = len(audio) / float(sr)
    if dur_s <= 0.5:
        return [0.0]

    # Compute 20 ms RMS envelope -> onset flux -> phase alignment to bpm_hint
    hop = max(1, int(sr * 0.02))
    frames = [float(np.sqrt(np.mean(audio[i : i + hop] ** 2))) for i in range(0, len(audio) - hop, hop)]
    flux = np.maximum(0.0, np.diff(np.array(frames, dtype=np.float64), prepend=0.0))

    beat_period = 60.0 / max(40.0, min(200.0, bpm_hint))
    best_phase = 0.0
    best_score = -1.0
    for phase in np.linspace(0.0, beat_period, 25, endpoint=False):
        t = phase
        score = 0.0
        while t < dur_s:
            idx = min(len(flux) - 1, int(round(t / 0.02)))
            score += float(flux[idx])
            t += beat_period
        if score > best_score:
            best_score = score
            best_phase = float(phase)

    beats: list[float] = []
    t = best_phase
    while t <= dur_s + 0.01:
        beats.append(round(t, 3))
        t += beat_period
    return beats


def snap_cuts_to_beats(
    sentence_durations_s: list[float],
    base_pause_s: float,
    beat_times_s: list[float] | None,
    max_shift_s: float = 0.15,
) -> BeatSnapResult:
    """Snap each sentence cut to the nearest beat within ±max_shift_s by adjusting pause lengths only."""
    if not sentence_durations_s:
        return BeatSnapResult([], [], [])

    cuts: list[float] = []
    offsets: list[float] = []
    pauses: list[float] = []
    cursor = 0.0

    for idx, dur in enumerate(sentence_durations_s):
        is_last = idx == len(sentence_durations_s) - 1
        pause = 0.0 if is_last else base_pause_s
        raw_cut = cursor + dur + pause

        if beat_times_s and not is_last:
            nearest = min(beat_times_s, key=lambda b: abs(b - raw_cut))
            diff = nearest - raw_cut
            if abs(diff) <= max_shift_s and (pause + diff) >= 0.05:
                pause += diff
                raw_cut = cursor + dur + pause
                offsets.append(round(raw_cut - nearest, 3))
            else:
                offsets.append(round(raw_cut - nearest, 3))
        else:
            offsets.append(0.0)

        pauses.append(round(pause, 3))
        cuts.append(round(raw_cut, 3))
        cursor = raw_cut

    return BeatSnapResult(cut_times_s=cuts, offsets_s=offsets, pause_deltas_s=pauses)


def mix_voice_music_sfx(
    voice_wav: Path | str,
    out_wav: Path | str,
    *,
    sfx_wav: Path | str | None = None,
    music_wav: Path | str | None = None,
    music_duck_db: float = -20.0,
    sample_rate: int = EXPECTED_SAMPLE_RATE,
) -> Path:
    """Master voice + optional sidechain-ducked music + optional SFX with two-pass loudnorm."""
    out_p = Path(out_wav)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    inputs = ["-i", str(voice_wav)]
    filter_parts: list[str] = []
    mix_labels = ["[0:a]"]
    idx = 1

    if music_wav is not None and Path(music_wav).is_file():
        inputs.extend(["-stream_loop", "-1", "-i", str(music_wav)])
        # Energy arc (hook +1.5 dB -> body 0 dB -> pivot/climax +1.5 dB -> CTA -1.5 dB) + sidechain ducking
        arc_expr = (
            "if(lt(t,4.5),1.188,if(lt(t,22.0),1.0,if(lt(t,39.0),1.188,0.841)))"
        )
        filter_parts.append(
            f"[{idx}:a]volume={music_duck_db}dB,volume='{arc_expr}':eval=frame[m_low];"
            f"[m_low][0:a]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=300[m_duck]"
        )
        mix_labels.append("[m_duck]")
        idx += 1

    if sfx_wav is not None and Path(sfx_wav).is_file():
        inputs.extend(["-i", str(sfx_wav)])
        mix_labels.append(f"[{idx}:a]")
        idx += 1

    if len(mix_labels) == 1:
        # Voice only -> two-pass loudnorm to -14.0 LUFS, TP=-1.8
        import json as _json
        r1 = subprocess.run(
            ["ffmpeg", "-y", *inputs, "-af", "loudnorm=I=-14.0:TP=-1.8:LRA=7.0:print_format=json", "-f", "null", "-"],
            capture_output=True, text=True, check=True,
        )
        js, je = r1.stderr.rfind("{"), r1.stderr.rfind("}") + 1
        m = _json.loads(r1.stderr[js:je]) if (js != -1 and je > js) else {}
        af2 = (
            f"loudnorm=I=-14.0:TP=-1.8:LRA=7.0:measured_I={m['input_i']}:measured_LRA={m['input_lra']}"
            f":measured_TP={m['input_tp']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
            if m else "loudnorm=I=-14.0:TP=-1.8:LRA=7.0"
        )
        subprocess.run(
            ["ffmpeg", "-y", *inputs, "-af", af2, "-ar", str(sample_rate), "-ac", "1", str(out_p)],
            check=True, capture_output=True,
        )
        return out_p

    import json as _json
    fc_base = ";".join(
        filter_parts + [f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0[mixed]"]
    )
    fc1 = f"{fc_base};[mixed]loudnorm=I=-13.0:TP=-1.6:LRA=7.0:print_format=json[out]"
    r1 = subprocess.run(
        ["ffmpeg", "-y", *inputs, "-filter_complex", fc1, "-map", "[out]", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    js, je = r1.stderr.rfind("{"), r1.stderr.rfind("}") + 1
    m = _json.loads(r1.stderr[js:je]) if (js != -1 and je > js) else {}
    ln2 = (
        f"loudnorm=I=-13.0:TP=-1.6:LRA=7.0:measured_I={m['input_i']}:measured_LRA={m['input_lra']}"
        f":measured_TP={m['input_tp']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
        if m else "loudnorm=I=-13.0:TP=-1.6:LRA=7.0"
    )
    fc2 = f"{fc_base};[mixed]{ln2}[out]"
    subprocess.run(
        ["ffmpeg", "-y", *inputs, "-filter_complex", fc2, "-map", "[out]", "-ar", str(sample_rate), "-ac", "1", str(out_p)],
        check=True,
        capture_output=True,
    )
    return out_p
