"""Run a complete-script, portrait-free FinReel render without the web server."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from src.app.worker import default_stage_runner


def main() -> None:
    script = os.environ.get("FINREEL_SCRIPT", "").strip()
    if not script:
        script = Path("scripts/sample_emergency_fund.txt").read_text(encoding="utf-8").strip()
    if len(script.split()) < 40:
        raise ValueError("Provide a complete narration of at least 40 words.")
    out = Path("outputs/cloud-sample").resolve()
    out.mkdir(parents=True, exist_ok=True)
    Path("video/public").mkdir(parents=True, exist_ok=True)
    job = {
        "id": "cloud_sample", "job_dir": str(out), "idea": script,
        "creator_take": "A small emergency fund can give you time to choose.",
        "sources": "", "mode": "story", "avatar_pos": "none",
        "visual_style": "animated", "music_choice": "none", "voice_speed": 1.0,
        "aspect_ratio": "9:16", "caption_language": "en", "headline_language": "en",
    }
    durations = {}
    start = time.monotonic()
    for stage in ("script", "voice", "cutout", "render"):
        print(f"Starting {stage}", flush=True)
        stage_start = time.monotonic()
        default_stage_runner(stage, job, {})
        durations[stage] = round(time.monotonic() - stage_start, 2)
        print(f"Finished {stage}: {durations[stage]} seconds", flush=True)
    durations["pipeline_total"] = round(time.monotonic() - start, 2)
    (out / "timings.json").write_text(json.dumps(durations, indent=2), encoding="utf-8")
    print(json.dumps(durations), flush=True)


if __name__ == "__main__":
    main()
