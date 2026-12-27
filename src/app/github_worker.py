"""Optional single-process worker for complete-script GitHub render jobs."""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

import httpx

from src.app.db import JobDatabase
from src.app.github_cloud import GitHubCloud


class GitHubWorker:
    """Dispatch once, then poll a uniquely identified run and retrieve its output.

    The request is recorded before dispatch. If dispatch has an uncertain result,
    the worker fails closed rather than silently creating a duplicate job.
    """

    def __init__(self, db: JobDatabase, cloud: GitHubCloud, poll_interval_s: float = 10):
        self.db, self.cloud, self.poll_interval_s = db, cloud, poll_interval_s
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="finreel-github-worker")
        self._thread.start()

    def stop(self, timeout: float = 2) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout)

    def process_one_job(self) -> bool:
        job = self.db.next_pending_job()
        if not job:
            return False
        job_id = job["id"]
        job_dir = Path(job["job_dir"])
        job_dir.mkdir(parents=True, exist_ok=True)
        state_file = job_dir / "cloud-request.json"
        try:
            if job.get("visual_style") != "animated" or job.get("plan_only"):
                raise ValueError("Cloud rendering currently supports complete-script 2D animation only; plan-only and classic styles are unavailable.")
            if len(job["idea"].split()) < 40:
                raise ValueError("Cloud rendering currently requires a complete script of at least 40 words.")
            if not state_file.exists():
                state = {"request_id": uuid.uuid4().hex, "created": time.time(), "dispatch": "uncertain"}
                state_file.write_text(json.dumps(state), encoding="utf-8")
                self.db.update_job(job_id, status="render", error="")
                self.cloud.dispatch(state["request_id"], job["idea"], job.get("creator_take") or "", job.get("sources") or "", float(job.get("voice_speed") or 1))
                state["dispatch"] = "sent"
                state_file.write_text(json.dumps(state), encoding="utf-8")
                return True
            state = json.loads(state_file.read_text(encoding="utf-8"))
            run = self.cloud.find_run(state["request_id"])
            if not run:
                if time.time() - float(state["created"]) > 180:
                    raise RuntimeError("The GitHub run could not be found. Check Actions before retrying to avoid duplicates.")
                return True
            if run.get("status") != "completed":
                self.db.update_job(job_id, status="render", error="")
                return True
            if run.get("conclusion") != "success":
                raise RuntimeError("The GitHub render failed. Check the workflow run for details.")
            self.cloud.download_artifact(int(run["id"]), job_dir)
            result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
            if result.get("request_id") != state["request_id"] or result.get("status") != "done":
                raise RuntimeError("The downloaded render did not match the requested job.")
            required = [job_dir / name for name in ("video.mp4", "metadata.txt", "script.json", "sync.json")]
            if not all(path.is_file() for path in required):
                raise RuntimeError("The downloaded render is missing required files.")
            self.db.update_job(job_id, status="done", last_completed_stage="render", error="", video_path=str(required[0]), metadata_path=str(required[1]))
        except (httpx.TimeoutException, httpx.NetworkError):
            # A timed-out dispatch may still have succeeded. Keep its recorded
            # request ID and look for the run next time instead of resending.
            self.db.update_job(job_id, status="render", error="")
        except Exception as exc:
            # Do not expose provider response bodies or tokens through the UI.
            message = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else "Cloud job failed. Check GitHub Actions and server logs."
            self.db.update_job(job_id, status="failed", error=message)
        return True

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            self.process_one_job()
            self._stop_event.wait(self.poll_interval_s)
