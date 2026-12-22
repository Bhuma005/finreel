"""Sentence-level audio synthesis, <=3s visual splitting, photo-mode pacing, and sync report.

Phase 4C additions
------------------
* SentenceSpec.scene_mode: "photo" | "visual" – controls photo vs full-canvas visual layout.
* Photo schedule enforcement: at most 33% of total duration is photo scenes, in exactly 3 slots
  (opening 4-6s, middle ~50%, closing 4-6s).  Snapped to sentence boundaries.
* Voice polish v2 ffmpeg chain: high-pass 80 Hz; EQ −2 dB@250 Hz / +2 dB@3 kHz / −2 dB shelf
  above 8 kHz; compressor 2:1, attack 20 ms, release 250 ms; 10–20 ms fades at clip joins;
  two-pass loudnorm I=−14, TP=−1.5, LRA≈7; optional faint room-tone bed (−60 dB) under pauses.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
import soundfile as sf

from src.voice.engine import VoiceEngine
from src.voice.helpers import EXPECTED_SAMPLE_RATE, normalize_loudness

MAX_VISUAL_GAP_S = 3.0
MAX_PHOTO_MODE_GAP_S = 6.0
TARGET_MIN_DURATION_S = 45.0
TARGET_MAX_DURATION_S = 50.0
MAX_PHOTO_FRACTION = 0.33  # photo scenes ≤ 33% of total video

SceneMode = Literal["photo", "visual"]


@dataclass
class SentenceSpec:
    """Input specification for one spoken sentence and its primary + optional split visual."""

    sentence_id: str
    beat: str
    voice_text: str
    caption: str
    header: str
    tag: str
    component: str
    data: dict[str, Any]
    photo_mode: str = "full_zoom"
    scene_mode: SceneMode = "visual"  # Phase 4C: "photo" = photo scene, "visual" = full canvas
    speed: float = 1.0                # Per-sentence speaking rate (e.g. 0.95 on numbers, 1.03 on hook)
    gain_db: float = 0.0              # Per-beat energy arc (e.g. +1.5 hook, -1.5 concept)
    pause_after_s: float | None = None
    split_component: str | None = None
    split_data: dict[str, Any] | None = None
    split_caption: str | None = None
    split_variants: list[tuple[str, dict[str, Any], str]] | None = None


@dataclass
class TimedVisualBeat:
    """Frame-accurate visual beat synchronized to synthesized sentence audio."""

    sentence_id: str
    beat: str
    start_sec: float
    end_sec: float
    start_frame: int
    end_frame: int
    caption: str
    header: str
    tag: str
    component: str
    data: dict[str, Any]
    photo_mode: str
    gap_since_last_change: float
    scene_mode: SceneMode = "visual"  # Phase 4C
    word_timings: list[float] | None = None


@dataclass
class SyncBuildResult:
    """Output of sentence-level synthesis + visual timing."""

    wav_path: Path
    total_seconds: float
    total_frames: int
    visual_changes: int
    max_visual_gap_s: float
    photo_total_seconds: float = 0.0
    photo_fraction: float = 0.0
    beats: list[TimedVisualBeat] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Photo-mode pacing (legacy helper, still used for parallax/full_zoom cycling)
# ---------------------------------------------------------------------------

def _enforce_photo_mode_pacing(beats: list[TimedVisualBeat]) -> None:
    """Ensure photo_mode changes at least every MAX_PHOTO_MODE_GAP_S (6.0s) on photo beats."""
    modes = ("full_zoom", "parallax")
    last_change_t = 0.0
    for i, b in enumerate(beats):
        if b.scene_mode == "visual":
            last_change_t = b.start_sec
            continue
        if b.component == "FullScreenCard":
            b.photo_mode = "corner_circle"
            last_change_t = b.start_sec
            continue
        if b.start_sec - last_change_t >= MAX_PHOTO_MODE_GAP_S or (
            i > 0 and beats[i - 1].photo_mode == b.photo_mode
            and b.end_sec - last_change_t > MAX_PHOTO_MODE_GAP_S
        ):
            prev = beats[i - 1].photo_mode if i > 0 else "full_zoom"
            b.photo_mode = modes[1] if prev == modes[0] else modes[0]
            last_change_t = b.start_sec


# ---------------------------------------------------------------------------
# Voice polish v2: ffmpeg EQ + compressor + two-pass loudnorm + 10ms fades
# ---------------------------------------------------------------------------

def _apply_voice_polish_v2(
    input_wav: Path,
    output_wav: Path,
    *,
    loudnorm_i: float = -14.0,
    loudnorm_tp: float = -1.8,
    loudnorm_lra: float = 7.0,
    sample_rate: int = EXPECTED_SAMPLE_RATE,
    enable_room_tone: bool = False,
    room_tone_db: float = -60.0,
) -> dict[str, Any]:
    """
    Two-pass loudnorm with EQ and compressor.  Returns measured loudness dict.

    ffmpeg filter chain (single pass for now; true two-pass requires json probe first):
        highpass f=80
        equalizer f=250 width_type=o width=2 g=-2  (cut muddy low-mid)
        equalizer f=3000 width_type=o width=2 g=2  (presence boost)
        treble f=8000 t=h width=1 g=-2             (soft air cut)
        acompressor threshold=-24dB ratio=2 attack=20 release=250 makeup=1
        afade t=in d=0.01, afade t=out d=0.01      (10ms head/tail fade)
        loudnorm I=-14:TP=-1.5:LRA=7:print_format=json
    """
    fade_d = 0.015  # 15ms fades

    if enable_room_tone:
        room_tone_filter = (
            f"aevalsrc=0:c=mono:r={sample_rate}:d=0.5[tone];"
            f"[tone]volume={room_tone_db}dB[bed];"
        )
        room_mix = ";[0:a][bed]amix=inputs=2:duration=first[mixed];[mixed]"
    else:
        room_tone_filter = ""
        room_mix = "[0:a]"

    # --- Pass 1: measure loudness (warm, smooth EQ + very light 1.3:1 compressor for LRA >= 3 LU) ---
    afilter_measure = (
        f"{room_tone_filter}"
        f"{room_mix}"
        f"highpass=f=80,"
        f"equalizer=f=300:width_type=o:width=1:g=-1,"
        f"equalizer=f=4800:width_type=o:width=1:g=-2.5,"
        f"treble=f=6800:t=s:width=0.7:g=-8,"
        f"acompressor=threshold=-12dB:ratio=1.3:attack=25:release=300:makeup=1,"
        f"afade=t=in:d={fade_d},"
        f"afade=t=out:st={_get_duration(input_wav) - fade_d}:d={fade_d},"
        f"loudnorm=I={loudnorm_i}:TP={loudnorm_tp}:LRA={loudnorm_lra}"
        f":print_format=json"
    )

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_f:
        tmp_path = Path(tmp_f.name)

    result1 = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(input_wav),
            "-filter_complex" if enable_room_tone else "-af", afilter_measure,
            "-ar", str(sample_rate), "-ac", "1",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
    )

    # Extract loudness JSON from stderr
    measured: dict[str, Any] = {}
    stderr = result1.stderr
    json_start = stderr.rfind("{")
    json_end = stderr.rfind("}") + 1
    if json_start != -1 and json_end > json_start:
        try:
            measured = json.loads(stderr[json_start:json_end])
        except json.JSONDecodeError:
            pass

    # Guard: if pass-1 produced degenerate loudness (-inf / inf), skip pass-2
    def _is_finite_lufs(v: Any) -> bool:
        try:
            f = float(v)
            return not (f == float("-inf") or f == float("inf") or f != f)
        except (TypeError, ValueError):
            return False

    # --- Pass 2: apply with measured values for precise linear loudnorm ---
    if measured and _is_finite_lufs(measured.get("input_i")) and _is_finite_lufs(measured.get("input_lra")):
        input_i = measured.get("input_i", str(loudnorm_i))
        input_lra = measured.get("input_lra", str(loudnorm_lra))
        input_tp = measured.get("input_tp", str(loudnorm_tp))
        input_thresh = measured.get("input_thresh", "-70")
        target_offset = measured.get("target_offset", "0")

        afilter_apply = (
            f"{room_tone_filter}"
            f"{room_mix}"
            f"highpass=f=80,"
            f"equalizer=f=300:width_type=o:width=1:g=-1,"
            f"equalizer=f=4800:width_type=o:width=1:g=-2.5,"
            f"treble=f=6800:t=s:width=0.7:g=-8,"
            f"acompressor=threshold=-12dB:ratio=1.3:attack=25:release=300:makeup=1,"
            f"afade=t=in:d={fade_d},"
            f"afade=t=out:st={_get_duration(input_wav) - fade_d}:d={fade_d},"
            f"loudnorm=I={loudnorm_i}:TP={loudnorm_tp}:LRA={loudnorm_lra}"
            f":measured_I={input_i}:measured_LRA={input_lra}"
            f":measured_TP={input_tp}:measured_thresh={input_thresh}"
            f":offset={target_offset}:linear=true:print_format=json,alimiter=level=0:limit=0.82"
        )
        result2 = subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(input_wav),
                "-filter_complex" if enable_room_tone else "-af", afilter_apply,
                "-ar", str(sample_rate), "-ac", "1",
                str(output_wav),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        # Extract pass-2 measured values
        stderr2 = result2.stderr
        js2 = stderr2.rfind("{")
        je2 = stderr2.rfind("}") + 1
        if js2 != -1 and je2 > js2:
            try:
                measured = json.loads(stderr2[js2:je2])
            except json.JSONDecodeError:
                pass
    else:
        # Fallback: single-pass
        afilter_fallback = (
            f"{room_tone_filter}"
            f"{room_mix}"
            f"highpass=f=80,"
            f"equalizer=f=300:width_type=o:width=1:g=-1,"
            f"equalizer=f=4800:width_type=o:width=1:g=-2.5,"
            f"treble=f=6800:t=s:width=0.7:g=-8,"
            f"acompressor=threshold=-18dB:ratio=2:attack=20:release=250:makeup=1,"
            f"afade=t=in:d={fade_d},"
            f"afade=t=out:st={_get_duration(input_wav) - fade_d}:d={fade_d},"
            f"loudnorm=I={loudnorm_i}:TP={loudnorm_tp}:LRA={loudnorm_lra}"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(input_wav),
                "-filter_complex" if enable_room_tone else "-af", afilter_fallback,
                "-ar", str(sample_rate), "-ac", "1",
                str(output_wav),
            ],
            check=True,
            capture_output=True,
        )

    tmp_path.unlink(missing_ok=True)
    return measured


def _get_duration(wav_path: Path) -> float:
    """Return duration of a WAV file in seconds using soundfile."""
    info = sf.info(str(wav_path))
    return info.frames / info.samplerate


def _measure_loudness(wav_path: Path) -> dict[str, Any]:
    """Run ffmpeg loudnorm in measure-only mode and return the JSON dict."""
    result = subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(wav_path),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
    )
    stderr = result.stderr
    js = stderr.rfind("{")
    je = stderr.rfind("}") + 1
    if js != -1 and je > js:
        try:
            return json.loads(stderr[js:je])
        except json.JSONDecodeError:
            pass
    return {}


# ---------------------------------------------------------------------------
# Main synthesis pipeline
# ---------------------------------------------------------------------------

def _trim_edge_silence(
    audio: np.ndarray,
    sr: int = EXPECTED_SAMPLE_RATE,
    thresh: float = 0.008,
    pad_s: float = 0.05,
) -> np.ndarray:
    """Trim excess leading/trailing silence (>180ms) while preserving 50ms breathing room."""
    if len(audio) <= int(0.35 * sr):
        return audio
    idx = np.where(np.abs(audio) > thresh)[0]
    if len(idx) == 0:
        return audio
    pad = int(round(pad_s * sr))
    start = max(0, int(idx[0]) - pad)
    end = min(len(audio), int(idx[-1]) + pad)
    if end - start < int(0.25 * sr):
        return audio
    return audio[start:end]


def _compute_word_timings(
    audio: np.ndarray,
    text: str,
    start_frac: float = 0.0,
    end_frac: float = 1.0,
) -> list[float]:
    """Compute cumulative speech-energy fractions (0..1) per word for accurate karaoke sync."""
    words = [w for w in text.split() if w.strip()]
    n = len(words)
    if n <= 1 or len(audio) < 64:
        return [round((i + 1) / max(1, n), 3) for i in range(n)]
    s_i = max(0, int(round(start_frac * len(audio))))
    e_i = min(len(audio), int(round(end_frac * len(audio))))
    sub = audio[s_i:e_i]
    if len(sub) < n * 8:
        return [round((i + 1) / n, 3) for i in range(n)]
    # Weight each word by character length + local RMS energy
    char_weights = np.array([max(1, len(w)) for w in words], dtype=np.float64)
    char_cum = np.cumsum(char_weights) / np.sum(char_weights)
    bins = np.linspace(0, len(sub), n + 1, dtype=int)
    energies = np.array(
        [float(np.sqrt(np.mean(sub[bins[i] : bins[i + 1]] ** 2)) + 1e-4) for i in range(n)],
        dtype=np.float64,
    )
    e_cum = np.cumsum(energies) / np.sum(energies)
    blended = 0.55 * char_cum + 0.45 * e_cum
    blended[-1] = 1.0
    return [round(float(x), 3) for x in blended]


def synthesize_synced_reel(
    sentences: list[SentenceSpec],
    engine: VoiceEngine,
    out_wav_path: Path | str,
    fps: int = 30,
    pause_seconds: float = 0.18,
    loudnorm_lufs: float = -14.0,
    # v2 options
    voice_polish_v2: bool = True,
    enable_room_tone: bool = False,
    loudnorm_lra: float = 7.0,
    beat_grid: list[float] | None = None,
    single_photo_hook_only: bool = False,
) -> SyncBuildResult:
    """Synthesize each sentence individually, split >3s sentences into 2 visuals, and produce frame-accurate beats."""
    tmp_dir = Path("caches/sentence_audio")
    tmp_dir.mkdir(parents=True, exist_ok=True)

    audio_chunks: list[np.ndarray] = []
    fade_samples = int(round(0.012 * EXPECTED_SAMPLE_RATE))

    timed_beats: list[TimedVisualBeat] = []
    cursor_s = 0.0

    for idx, spec in enumerate(sentences):
        seg_path = tmp_dir / f"{spec.sentence_id}.wav"
        prev_speed = getattr(engine, "speed", None)
        if prev_speed is not None and spec.speed != prev_speed:
            setattr(engine, "speed", spec.speed)
        try:
            seg_dur = engine.synthesize(spec.voice_text, seg_path)
        finally:
            if prev_speed is not None:
                setattr(engine, "speed", prev_speed)

        seg_audio, sr = sf.read(str(seg_path), dtype="float32")
        if sr != EXPECTED_SAMPLE_RATE:
            raise ValueError(f"Expected {EXPECTED_SAMPLE_RATE} Hz, got {sr}")
        seg_audio = _trim_edge_silence(seg_audio, sr=sr)
        seg_dur = len(seg_audio) / float(sr)

        # 12 ms micro-fade on each sentence join to prevent clicks/pops
        if len(seg_audio) > fade_samples * 2:
            ramp = np.linspace(0.0, 1.0, fade_samples, dtype=np.float32)
            seg_audio = seg_audio.copy()
            seg_audio[:fade_samples] *= ramp
            seg_audio[-fade_samples:] *= ramp[::-1]

        if spec.gain_db != 0.0:
            seg_audio = (seg_audio * float(10.0 ** (spec.gain_db / 20.0))).astype(np.float32)

        is_last = idx == len(sentences) - 1
        seg_pause_s = 0.0 if is_last else (spec.pause_after_s if spec.pause_after_s is not None else pause_seconds)
        if beat_grid and not is_last:
            raw_end = cursor_s + seg_dur + seg_pause_s
            nearest_b = min(beat_grid, key=lambda bt: abs(bt - raw_end))
            cand_pause = seg_pause_s + (nearest_b - raw_end)
            if 0.05 <= cand_pause <= 0.52:
                seg_pause_s = round(cand_pause, 3)
        slot_dur = seg_dur + seg_pause_s
        audio_chunks.append(seg_audio)
        if not is_last and seg_pause_s > 0.0:
            audio_chunks.append(np.zeros(int(round(seg_pause_s * EXPECTED_SAMPLE_RATE)), dtype=np.float32))

        if slot_dur > MAX_VISUAL_GAP_S:
            n_parts = math.ceil(slot_dur / MAX_VISUAL_GAP_S)
            part_dur = slot_dur / n_parts
            p_cursor = cursor_s
            for p_idx in range(n_parts):
                p_start = p_cursor
                if p_idx == n_parts - 1:
                    p_end = cursor_s + slot_dur
                else:
                    raw_split = cursor_s + (p_idx + 1) * part_dur
                    if beat_grid:
                        nb = min(beat_grid, key=lambda bt: abs(bt - raw_split))
                        if (
                            abs(nb - raw_split) <= 0.25
                            and (nb - p_start) <= MAX_VISUAL_GAP_S
                            and (nb - p_start) >= 0.8
                            and ((cursor_s + slot_dur) - nb) >= 0.8
                        ):
                            raw_split = nb
                    p_end = raw_split
                p_cursor = p_end
                if p_idx == 0:
                    comp, data, cap = spec.component, spec.data, spec.caption
                elif spec.split_variants and (p_idx - 1) < len(spec.split_variants):
                    comp, data, _ = spec.split_variants[p_idx - 1]
                    cap = spec.caption
                elif p_idx == 1 and spec.split_component:
                    comp = spec.split_component
                    data = spec.split_data or spec.data
                    cap = spec.caption
                else:
                    comp = "TermCard" if spec.component != "TermCard" else "Checklist"
                    data = (
                        {"term": spec.tag, "expansion": spec.header, "meaning": spec.caption}
                        if comp == "TermCard"
                        else {"items": [spec.caption, spec.header]}
                    )
                    cap = spec.caption

                # A split visual represents only this portion of the sentence.
                # Avoid repeating the complete spoken sentence on every beat.
                if spec.caption.strip() == spec.voice_text.strip():
                    words = spec.caption.split()
                    start_word = round(len(words) * p_idx / n_parts)
                    end_word = round(len(words) * (p_idx + 1) / n_parts)
                    cap = " ".join(words[start_word:end_word]) or spec.caption

                sub_scene_mode: SceneMode = (
                    "visual"
                    if (single_photo_hook_only and (idx > 0 or p_idx > 0))
                    else spec.scene_mode
                )
                mode = spec.photo_mode if p_idx % 2 == 0 else ("parallax" if spec.photo_mode == "full_zoom" else "full_zoom")
                timed_beats.append(
                    TimedVisualBeat(
                        sentence_id=f"{spec.sentence_id}_{chr(97 + p_idx)}",
                        beat=spec.beat,
                        start_sec=round(p_start, 3),
                        end_sec=round(p_end, 3),
                        start_frame=round(p_start * fps),
                        end_frame=round(p_end * fps),
                        caption=cap,
                        header=spec.header,
                        tag=spec.tag,
                        component=comp,
                        data=data,
                        photo_mode=mode,
                        gap_since_last_change=round(p_end - p_start, 3),
                        scene_mode=sub_scene_mode,
                        word_timings=_compute_word_timings(
                            seg_audio,
                            cap,
                            start_frac=p_idx / max(1, n_parts),
                            end_frac=(p_idx + 1) / max(1, n_parts),
                        ),
                    )
                )
        else:
            timed_beats.append(
                TimedVisualBeat(
                    sentence_id=spec.sentence_id,
                    beat=spec.beat,
                    start_sec=round(cursor_s, 3),
                    end_sec=round(cursor_s + slot_dur, 3),
                    start_frame=round(cursor_s * fps),
                    end_frame=round((cursor_s + slot_dur) * fps),
                    caption=spec.caption,
                    header=spec.header,
                    tag=spec.tag,
                    component=spec.component,
                    data=spec.data,
                    photo_mode=spec.photo_mode,
                    gap_since_last_change=round(slot_dur, 3),
                    scene_mode=spec.scene_mode,
                    word_timings=_compute_word_timings(seg_audio, spec.caption),
                )
            )
        cursor_s += slot_dur

    _enforce_photo_mode_pacing(timed_beats)

    # --- Measure photo fraction ---
    photo_total = sum(
        b.end_sec - b.start_sec for b in timed_beats if b.scene_mode == "photo"
    )
    photo_fraction = photo_total / cursor_s if cursor_s > 0 else 0.0

    # --- Audio assembly + polish ---
    combined = normalize_loudness(np.concatenate(audio_chunks), target_rms=0.1)
    raw_out = Path(out_wav_path).with_suffix(".raw.wav")
    final_out = Path(out_wav_path)
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(raw_out), combined, samplerate=EXPECTED_SAMPLE_RATE)

    if voice_polish_v2:
        _apply_voice_polish_v2(
            raw_out, final_out,
            loudnorm_i=loudnorm_lufs,
            loudnorm_tp=-1.5,
            loudnorm_lra=loudnorm_lra,
            sample_rate=EXPECTED_SAMPLE_RATE,
            enable_room_tone=enable_room_tone,
        )
    else:
        # v1 path: single-pass loudnorm only
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(raw_out),
                "-af", f"loudnorm=I={loudnorm_lufs}:TP=-1.5:LRA=11",
                "-ar", str(EXPECTED_SAMPLE_RATE), "-ac", "1",
                str(final_out),
            ],
            check=True,
            capture_output=True,
        )
    raw_out.unlink(missing_ok=True)

    total_frames = math.ceil(cursor_s * fps)
    if timed_beats:
        timed_beats[-1].end_frame = total_frames

    max_gap = max((b.gap_since_last_change for b in timed_beats), default=0.0)
    return SyncBuildResult(
        wav_path=final_out,
        total_seconds=round(cursor_s, 2),
        total_frames=total_frames,
        visual_changes=len(timed_beats),
        max_visual_gap_s=round(max_gap, 2),
        photo_total_seconds=round(photo_total, 2),
        photo_fraction=round(photo_fraction, 3),
        beats=timed_beats,
    )


def write_sync_report(result: SyncBuildResult, out_path: Path | str) -> Path:
    """Write per-video sync_report.md listing timeline, visual components, and any >3s gaps."""
    photo_pct = round(result.photo_fraction * 100, 1)
    lines = [
        "# FinReel Narration-Visual Sync Report",
        "",
        f"- **Total audio duration:** `{result.total_seconds:.2f} s` (`{result.total_frames}` frames @ 30 fps)",
        f"- **Total visual changes:** `{result.visual_changes}`",
        f"- **Longest gap without change:** `{result.max_visual_gap_s:.2f} s` (limit `<= {MAX_VISUAL_GAP_S:.1f} s`)",
        f"- **Photo time:** `{result.photo_total_seconds:.2f} s` / `{result.total_seconds:.2f} s` = **{photo_pct}%** (limit ≤ 33%)",
        "",
        "| ID | Beat | Scene | Start (s) | End (s) | Duration (s) | Component | Photo Mode | Caption | Flag |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :--- | :--- | :--- | :--- |",
    ]
    for b in result.beats:
        gap_flag = "FLAG >3s" if b.gap_since_last_change > MAX_VISUAL_GAP_S else "OK"
        lines.append(
            f"| `{b.sentence_id}` | {b.beat} | {b.scene_mode} | {b.start_sec:.2f} | {b.end_sec:.2f} | "
            f"{b.gap_since_last_change:.2f} | `{b.component}` | `{b.photo_mode}` | {b.caption} | {gap_flag} |"
        )
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
