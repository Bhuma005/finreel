"""Phase 1 benchmark: synthesize 3 Telugu lines with IndicF5 and report speed & RAM."""

from __future__ import annotations

import os
import time
from pathlib import Path

import psutil

from src.voice.engine import IndicF5Engine

TEST_LINES = [
    "నమస్కారం! ఈ రోజు ఎస్ఐపీ అంటే ఏమిటో సులభంగా తెలుసుకుందాం.",
    "ప్రతి నెల చిన్న మొత్తం పెట్టుబడి పెడితే, కాలంతో పాటు అది పెద్దదిగా మారుతుంది.",
    "ఇది సలహా కాదు, కేవలం అవగాహన కోసం మాత్రమే.",
]


def main() -> None:
    process = psutil.Process(os.getpid())
    out_dir = Path("outputs/voice_test")
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Loading IndicF5Engine (model loads once)...")
    t_load_start = time.perf_counter()
    engine = IndicF5Engine(voice_dir="voice/default", cache_dir="caches/voice")
    t_load = time.perf_counter() - t_load_start
    ram_after_load_mb = process.memory_info().rss / (1024 * 1024)
    print(f"Model loaded in {t_load:.2f}s | RSS RAM: {ram_after_load_mb:.1f} MB\n")

    peak_ram_mb = ram_after_load_mb
    for idx, line in enumerate(TEST_LINES, start=1):
        out_path = out_dir / f"line_{idx}.wav"
        t0 = time.perf_counter()
        audio_sec = engine.synthesize(line, out_path)
        wall_sec = time.perf_counter() - t0
        rtf = wall_sec / audio_sec if audio_sec > 0 else float("inf")

        rss_mb = process.memory_info().rss / (1024 * 1024)
        peak_ram_mb = max(peak_ram_mb, rss_mb)

        print(f"Line {idx}: {out_path}")
        print(f"  audio_seconds      : {audio_sec:.2f} s")
        print(f"  wall_clock_seconds : {wall_sec:.2f} s")
        print(f"  real_time_factor   : {rtf:.2f}x")
        print(f"  peak_ram           : {peak_ram_mb:.1f} MB\n")


if __name__ == "__main__":
    main()
