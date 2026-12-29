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
    private_job_id = os.environ.get("FINREEL_PRIVATE_JOB_ID", "").strip()
    request_id = os.environ.get("FINREEL_REQUEST_ID", "").strip() or "manual"
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", request_id):
        raise ValueError("Request ID must contain 1–64 letters, digits, underscores or hyphens.")
    out = Path("outputs/cloud-sample").resolve()
    out.mkdir(parents=True, exist_ok=True)
    private_db = None
    private_record = None
    settings = {}
    if private_job_id:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", private_job_id):
            raise ValueError("Invalid private job ID.")
        from src.app.postgres_db import PostgresJobDatabase
        private_db = PostgresJobDatabase(os.environ.get("FINREEL_DATABASE_URL", ""))
        private_record = private_db.get_job(private_job_id)
        if not private_record:
            raise ValueError("Private job not found.")
        private_db.restore_files(private_job_id, out, ["cloud-request.json"])
        state = json.loads((out / "cloud-request.json").read_text(encoding="utf-8"))
        if state.get("request_id") != request_id:
            raise ValueError("Private request does not match the recorded job.")
        settings = private_db.get_settings()
    script = str(private_record["idea"] if private_record else os.environ.get("FINREEL_SCRIPT", "")).strip()
    if not script:
        script = Path("scripts/sample_emergency_fund.txt").read_text(encoding="utf-8").strip()
    is_complete_script = len(script.split()) >= 40
    if not is_complete_script and not (os.environ.get("GEMINI_API_KEY", "").strip() or os.environ.get("GROQ_API_KEY", "").strip()):
        raise ValueError("A short idea requires a configured Gemini or Groq key; otherwise provide a complete narration of at least 40 words.")
    plan_only = bool(private_record["plan_only"]) if private_record else os.environ.get("FINREEL_PLAN_ONLY", "").lower() in ("1", "true", "yes")
    Path("video/public").mkdir(parents=True, exist_ok=True)
    try:
        speed = float(private_record["voice_speed"] if private_record else os.environ.get("FINREEL_VOICE_SPEED", "1.0"))
    except ValueError as exc:
        raise ValueError("Voice speed must be a number between 0.85 and 1.3.") from exc
    if not 0.85 <= speed <= 1.3:
        raise ValueError("Voice speed must be between 0.85 and 1.3.")
    creator_take = str(private_record["creator_take"] if private_record else os.environ.get("FINREEL_CREATOR_TAKE", "")).strip()
    job = {
        "id": "cloud_sample", "job_dir": str(out), "idea": script,
        "creator_take": creator_take,
        "sources": str(private_record["sources"] if private_record else os.environ.get("FINREEL_SOURCES", "")).strip(), "mode": "story", "avatar_pos": "none",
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
                    default_stage_runner("script", job, settings)
            else:
                default_stage_runner(stage, job, settings)
            durations[stage] = round(time.monotonic() - stage_start, 2)
            print(f"Finished {stage}: {durations[stage]} seconds", flush=True)
            if stage == "script" and plan_only:
                durations["pipeline_total"] = round(time.monotonic() - start, 2)
                (out / "timings.json").write_text(json.dumps(durations, indent=2), encoding="utf-8")
                (out / "result.json").write_text(json.dumps({"request_id": request_id, "status": "planned", "stage": "script", "timings": durations}), encoding="utf-8")
                if private_db:
                    private_db.store_files(private_job_id, out, ["script.json", "result.json", "timings.json"])
                return
    except Exception:
        (out / "result.json").write_text(json.dumps({"request_id": request_id, "status": "failed", "stage": stage}), encoding="utf-8")
        raise
    durations["pipeline_total"] = round(time.monotonic() - start, 2)
    (out / "timings.json").write_text(json.dumps(durations, indent=2), encoding="utf-8")
    (out / "result.json").write_text(json.dumps({"request_id": request_id, "status": "done", "stage": "render", "timings": durations}), encoding="utf-8")
    if private_db:
        private_db.store_files(private_job_id, out, ["video.mp4", "metadata.txt", "script.json", "sync.json", "result.json", "timings.json", "voice_mix.wav", "cutout_meta.json"])
    print(json.dumps(durations), flush=True)


if __name__ == "__main__":
    if os.environ.get("FINREEL_PRIVATE_JOB_ID", "").strip():
        try:
            main()
        except Exception:
            print("Private cloud job failed. Check provider and database configuration.", flush=True)
            raise SystemExit(1)
    else:
        main()
