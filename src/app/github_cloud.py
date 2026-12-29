"""Narrow GitHub Actions client for the Studio's cloud-render integration.

This module does not start jobs by itself; a future worker must persist the
request ID before calling dispatch so that an uncertain response is not retried.
"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any

import httpx


class GitHubCloud:
    WORKFLOW = "cloud-render.yml"
    ALLOWED_FILES = {"video.mp4", "metadata.txt", "script.json", "sync.json", "result.json", "timings.json", "voice_mix.wav", "cutout_meta.json"}
    MAX_UNCOMPRESSED = 200 * 1024 * 1024
    MAX_ARCHIVE = 64 * 1024 * 1024

    def __init__(self, repo: str, token: str, ref: str = "main", client: httpx.Client | None = None):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise ValueError("Expected a GitHub repository in owner/name form.")
        if not token:
            raise ValueError("A GitHub token is required.")
        self.repo, self.ref = repo, ref
        self.client = client or httpx.Client(timeout=30, follow_redirects=True)
        self.headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        self.base = f"https://api.github.com/repos/{repo}/actions"

    def dispatch(self, request_id: str, script: str, creator_take: str = "", sources: str = "", voice_speed: float = 1.0, plan_only: bool = False, private_job_id: str = "") -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", request_id):
            raise ValueError("Invalid request ID.")
        if not script.strip() and not private_job_id:
            raise ValueError("A title or complete script is required.")
        if private_job_id and not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", private_job_id):
            raise ValueError("Invalid private job ID.")
        if not 0.85 <= voice_speed <= 1.3:
            raise ValueError("Voice speed must be between 0.85 and 1.3.")
        inputs = {"request_id": request_id, "private_job_id": private_job_id}
        if not private_job_id:
            inputs.update({"script": script, "creator_take": creator_take, "sources": sources, "voice_speed": str(voice_speed), "plan_only": "true" if plan_only else "false"})
        response = self.client.post(f"{self.base}/workflows/{self.WORKFLOW}/dispatches", headers=self.headers, json={
            "ref": self.ref,
            "inputs": inputs,
        })
        response.raise_for_status()

    def find_run(self, request_id: str) -> dict[str, Any] | None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", request_id):
            raise ValueError("Invalid request ID.")
        response = self.client.get(f"{self.base}/workflows/{self.WORKFLOW}/runs", headers=self.headers,
                                   params={"event": "workflow_dispatch", "branch": self.ref, "per_page": 100})
        response.raise_for_status()
        matches = [run for run in response.json().get("workflow_runs", []) if run.get("display_title") == f"Cloud explainer {request_id}"]
        if len(matches) > 1:
            raise RuntimeError("More than one render matched this request; manual review is required.")
        return matches[0] if matches else None

    def download_artifact(self, run_id: int, destination: Path) -> None:
        if not isinstance(run_id, int) or run_id <= 0:
            raise ValueError("Invalid workflow run ID.")
        response = self.client.get(f"{self.base}/runs/{run_id}/artifacts", headers=self.headers)
        response.raise_for_status()
        artifacts = [a for a in response.json().get("artifacts", []) if a.get("name") == "finreel-cloud-render" and not a.get("expired")]
        if len(artifacts) != 1:
            raise RuntimeError("Expected one unexpired render artifact.")
        artifact_id = int(artifacts[0]["id"])
        archive_data = io.BytesIO()
        with self.client.stream("GET", f"{self.base}/artifacts/{artifact_id}/zip", headers=self.headers, timeout=120) as response:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                if archive_data.tell() + len(chunk) > self.MAX_ARCHIVE:
                    raise ValueError("Render artifact download is too large.")
                archive_data.write(chunk)
        archive_data.seek(0)
        destination.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive_data) as archive:
            entries = [entry for entry in archive.infolist() if not entry.is_dir()]
            if sum(entry.file_size for entry in entries) > self.MAX_UNCOMPRESSED:
                raise ValueError("Render artifact is too large.")
            for entry in entries:
                if entry.filename in self.ALLOWED_FILES:
                    with archive.open(entry) as src, (destination / entry.filename).open("wb") as dst:
                        import shutil
                        shutil.copyfileobj(src, dst)
