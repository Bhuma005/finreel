"""Run a complete-script, portrait-free FinReel render without the web server."""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from src.app.worker import default_stage_runner
from src.script.local_script import build_local_storyboard


def main() -> None:
    script = os.environ.get("FINREEL_SCRIPT", "").strip()
    if not script:
        script = Path("scripts/sample_emergency_fund.txt").read_text(encoding="utf-8").strip()
    is_complete_script = len(script.split()) >= 40
    if not is_complete_script and not (os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GROQ_API_KEY", "").strip()):
        raise ValueError("A short idea requires a configured Gemini or Groq key; otherwise provide a complete narration of at least 40 words.")
    plan_only = os.environ.get("FINREEL_PLAN_ONLY", "").lower() in ("1", "true", "yes")
    out = Path("outputs/cloud-sample").resolve()
    out.mkdir(parents=True, exist_ok=True)
    Path("video/public").mkdir(parents=True, exist_ok=True)
    try:
        speed = float(os.environ.get("FINREEL_VOICE_SPEED", "1.0"))
    except ValueError as exc:
        raise ValueError("Voice speed must be a number between 0.85 and 1.3.") from exc
    if not 0.85 <= speed <= 1.3:
        raise ValueError("Voice speed must be between 0.85 and 1.3.")
    creator_take = os.environ.get("FINREEL_CREATOR_TAKE", "").strip()
    request_id = os.environ.get("FINREEL_REQUEST_ID", "").strip() or "manual"
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", request_id):
        raise ValueError("Request ID must contain 1–64 letters, digits, underscores or hyphens.")
    job = {
        "id": "cloud_sample", "job_dir": str(out), "idea": script,
        "creator_take": creator_take,
        "sources": os.environ.get("FINREEL_SOURCES", "").strip(), "mode": "story", "avatar_pos": "none",
        "visual_style": "animated", "music_choice": "none", "voice_speed": speed,
        "aspect_ratio": "9:16", "caption_language": "en", "headline_language": "en",
    }
    durations = {}
    start = time.monotonic()
    stage = "script"
    try:
        for stage in ("script", "voice", "cutout", "render"):
            print(f"Starting {stage}", flush=True)
            stage_start = time.monotonic()
            if stage == "script":
                if is_complete_script:
                    sources = [s.strip() for s in job["sources"].split(",") if s.strip()]
                    storyboard = build_local_storyboard(script, creator_take=creator_take, sources=sources)
                    (out / "script.json").write_text(storyboard.model_dump_json(indent=2), encoding="utf-8")
                else:
                    default_stage_runner("script", job, {})
            else:
                default_stage_runner(stage, job, {})
            durations[stage] = round(time.monotonic() - stage_start, 2)
            print(f"Finished {stage}: {durations[stage]} seconds", flush=True)
            if stage == "script" and plan_only:
                durations["pipeline_total"] = round(time.monotonic() - start, 2)
                (out / "timings.json").write_text(json.dumps(durations, indent=2), encoding="utf-8")
                (out / "result.json").write_text(json.dumps({"request_id": request_id, "status": "planned", "stage": "script", "timings": durations}), encoding="utf-8")
                return
    except Exception:
        (out / "result.json").write_text(json.dumps({"request_id": request_id, "status": "failed", "stage": stage}), encoding="utf-8")
        raise
    durations["pipeline_total"] = round(time.monotonic() - start, 2)
    (out / "timings.json").write_text(json.dumps(durations, indent=2), encoding="utf-8")
    (out / "result.json").write_text(json.dumps({"request_id": request_id, "status": "done", "stage": "render", "timings": durations}), encoding="utf-8")
    print(json.dumps(durations), flush=True)


if __name__ == "__main__":
    main()
