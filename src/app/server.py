"""FastAPI local application server for FinReel Phase 5."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from src.app.db import JobDatabase
from src.app.safety import cleanup_old_renders, get_outputs_disk_usage, validate_uploaded_photo
from src.app.worker import JobWorker, StageRunner

STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"


class SettingsUpdate(BaseModel):
    voice_ref_dir: str
    music_dir: str


def create_app(
    db_path: Path | str = "caches/finreel_jobs.db",
    outputs_root: Path | str = "outputs/jobs",
    stage_runner: StageRunner | None = None,
    start_worker: bool = True,
) -> FastAPI:
    db = JobDatabase(db_path=db_path)
    worker = JobWorker(db=db, stage_runner=stage_runner)
    outputs_jobs_dir = Path(outputs_root)
    outputs_base_dir = outputs_jobs_dir.parent if outputs_jobs_dir.name == "jobs" else outputs_jobs_dir

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if start_worker:
            worker.start()
        try:
            yield
        finally:
            worker.stop()

    app = FastAPI(title="FinReel Local App", lifespan=lifespan)
    app.state.db = db
    app.state.worker = worker

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(STATIC_INDEX.read_text(encoding="utf-8"))

    @app.get("/api/jobs")
    def list_jobs() -> dict[str, Any]:
        return {"jobs": db.list_jobs()}

    @app.post("/api/jobs")
    async def create_job(
        idea: str = Form(...),
        mode: str = Form("auto"),
        photo: UploadFile = File(...),
    ) -> JSONResponse:
        if not idea.strip():
            raise HTTPException(status_code=400, detail="Idea cannot be empty.")

        job = db.create_job(idea=idea, photo_path="", outputs_root=outputs_jobs_dir, mode=mode)
        job_dir = Path(job["job_dir"])
        ext = Path(photo.filename or "photo.jpg").suffix.lower() or ".jpg"
        if ext not in (".jpg", ".jpeg", ".png", ".webp"):
            ext = ".jpg"
        photo_dest = job_dir / f"input_photo{ext}"
        photo_dest.write_bytes(await photo.read())

        try:
            photo_info = validate_uploaded_photo(photo_dest)
        except Exception as exc:
            db.delete_job(job["id"])
            raise HTTPException(status_code=400, detail=str(exc))

        updated = db.update_job(job["id"], photo_path=str(photo_dest))
        return JSONResponse({"job": updated, "photo_info": photo_info})

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job(job_id: str) -> dict[str, Any]:
        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        updated = db.retry_job(job_id)
        return {"job": updated}

    @app.delete("/api/jobs/{job_id}")
    def delete_job(job_id: str) -> dict[str, Any]:
        ok = db.delete_job(job_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"deleted": True, "id": job_id}

    @app.get("/api/jobs/{job_id}/video")
    def download_video(job_id: str, request: Request, download: bool = False):
        job = db.get_job(job_id)
        if not job or not job.get("video_path") or not Path(job["video_path"]).is_file():
            raise HTTPException(status_code=404, detail="Rendered video not found.")
        vid_path = Path(job["video_path"])
        if download:
            return FileResponse(
                vid_path,
                media_type="video/mp4",
                headers={"Content-Disposition": f'attachment; filename="{job_id}.mp4"'},
            )
        file_size = vid_path.stat().st_size
        range_hdr = request.headers.get("range")
        if range_hdr and range_hdr.startswith("bytes="):
            parts = range_hdr.replace("bytes=", "").split("-")
            start = int(parts[0]) if parts[0] else 0
            end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
            end = min(end, file_size - 1)
            length = max(0, end - start + 1)

            def _iter_range():
                with open(vid_path, "rb") as f:
                    f.seek(start)
                    rem = length
                    while rem > 0:
                        chunk = f.read(min(65536, rem))
                        if not chunk:
                            break
                        rem -= len(chunk)
                        yield chunk

            return StreamingResponse(
                _iter_range(),
                status_code=206,
                media_type="video/mp4",
                headers={
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Accept-Ranges": "bytes",
                    "Content-Length": str(length),
                },
            )
        return FileResponse(vid_path, media_type="video/mp4", headers={"Accept-Ranges": "bytes"})

    @app.get("/api/jobs/{job_id}/metadata")
    def download_metadata(job_id: str) -> FileResponse:
        job = db.get_job(job_id)
        if not job or not job.get("metadata_path") or not Path(job["metadata_path"]).is_file():
            raise HTTPException(status_code=404, detail="Metadata not found.")
        return FileResponse(
            job["metadata_path"],
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{job_id}_metadata.txt"'},
        )

    @app.get("/api/jobs/{job_id}/script")
    def get_job_script(job_id: str) -> dict[str, Any]:
        import json as _json

        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        sp = Path(job["job_dir"]) / "script.json"
        if not sp.is_file():
            raise HTTPException(status_code=404, detail="Script not generated yet.")
        return _json.loads(sp.read_text(encoding="utf-8"))

    @app.get("/api/settings")
    def get_settings() -> dict[str, str]:
        return db.get_settings()

    @app.post("/api/settings")
    def update_settings(payload: SettingsUpdate) -> dict[str, str]:
        return db.update_settings({"voice_ref_dir": payload.voice_ref_dir, "music_dir": payload.music_dir})

    @app.get("/api/disk")
    def disk_usage() -> dict[str, Any]:
        return get_outputs_disk_usage(outputs_base_dir)

    @app.post("/api/disk/cleanup")
    def disk_cleanup() -> dict[str, Any]:
        active = {
            j["id"]
            for j in db.list_jobs()
            if j["status"] in ("queued", "script", "voice", "cutout", "render")
        }
        res = cleanup_old_renders(outputs_base_dir, active_job_ids=active, keep_latest=3)
        res["usage"] = get_outputs_disk_usage(outputs_base_dir)
        return res

    return app


def _load_dotenv(env_path: Path | str = ".env") -> None:
    p = Path(env_path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main() -> None:
    _load_dotenv()
    port = int(os.environ.get("FINREEL_APP_PORT", "8000"))
    app = create_app()
    uvicorn.run(app, host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
