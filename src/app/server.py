"""FastAPI local application server for FinReel Phase 5."""

from __future__ import annotations

import hmac
import base64
import binascii
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from src.app.db import JobDatabase
from src.app.safety import cleanup_old_renders, get_outputs_disk_usage, redact_secrets, validate_uploaded_photo
from src.app.worker import JobWorker, StageRunner

logger = logging.getLogger(__name__)
STATIC_INDEX = Path(__file__).resolve().parent / "static" / "index.html"


class SettingsUpdate(BaseModel):
    voice_ref_dir: str
    music_dir: str
    channel_name: str = "@FinReelTelugu"
    disclaimer_text: str = "Educational only, not investment advice"
    allow_ai_images: str = "false"
    gemini_api_key: str = ""


def create_app(
    db_path: Path | str = "caches/finreel_jobs.db",
    outputs_root: Path | str = "outputs/jobs",
    stage_runner: StageRunner | None = None,
    start_worker: bool = True,
) -> FastAPI:
    backend = os.environ.get("FINREEL_RENDER_BACKEND", "local").strip().lower()
    if backend not in ("local", "github"):
        raise ValueError("FINREEL_RENDER_BACKEND must be local or github.")
    database_url = os.environ.get("FINREEL_DATABASE_URL", "").strip()
    cloud_scripting = os.environ.get("FINREEL_CLOUD_SCRIPTING_ENABLED", "").lower() in ("1", "true", "yes")
    if database_url:
        if backend != "github":
            raise ValueError("Postgres storage is currently supported only for GitHub rendering.")
        from src.app.postgres_db import PostgresJobDatabase
        db = PostgresJobDatabase(database_url)
    else:
        db = JobDatabase(db_path=db_path)
    if backend == "github":
        from src.app.github_cloud import GitHubCloud
        from src.app.github_worker import GitHubWorker
        cloud = GitHubCloud(os.environ.get("FINREEL_GITHUB_REPO", ""), os.environ.get("FINREEL_GITHUB_TOKEN", ""), os.environ.get("FINREEL_GITHUB_REF", "main"))
        worker = GitHubWorker(db=db, cloud=cloud, allow_ideas=cloud_scripting)
    else:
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

    def require_local_backend() -> None:
        if backend == "github":
            raise HTTPException(status_code=400, detail="This edit is not yet supported by GitHub cloud renders. Create a new complete-script job instead.")

    def restore_job_files(job: dict[str, Any], names: list[str]) -> None:
        if hasattr(db, "restore_files"):
            db.restore_files(job["id"], Path(job["job_dir"]), names)

    @app.middleware("http")
    async def _require_token_if_configured(request: Request, call_next):
        # Basic authentication lets native <video> and <audio> requests use the
        # browser's normal credentials. Only use this behind an HTTPS proxy.
        basic_password = os.environ.get("FINREEL_BASIC_PASSWORD", "")
        if basic_password:
            auth = request.headers.get("authorization") or ""
            scheme, _, encoded = auth.partition(" ")
            try:
                decoded = base64.b64decode(encoded, validate=True).decode("utf-8") if scheme.lower() == "basic" else ""
            except (binascii.Error, UnicodeDecodeError, ValueError):
                decoded = ""
            username, sep, password = decoded.partition(":")
            valid_user = hmac.compare_digest(username.encode("utf-8"), b"finreel")
            valid_password = hmac.compare_digest(password.encode("utf-8"), basic_password.encode("utf-8"))
            if not sep or not (valid_user and valid_password):
                return JSONResponse({"detail": "Unauthorized"}, status_code=401, headers={"WWW-Authenticate": 'Basic realm="FinReel", charset="UTF-8"'})
            if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-finreel-request") != "studio":
                return JSONResponse({"detail": "Missing request verification header"}, status_code=403)
            return await call_next(request)
        token = (os.environ.get("FINREEL_ACCESS_TOKEN") or "").strip()
        if token and request.url.path.startswith("/api/"):
            auth = request.headers.get("authorization") or ""
            expected = f"Bearer {token}"
            if not hmac.compare_digest(auth.encode("utf-8"), expected.encode("utf-8")):
                return JSONResponse({"detail": "Unauthorized"}, status_code=401)
        return await call_next(request)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(STATIC_INDEX.read_text(encoding="utf-8"))

    @app.get("/api/capabilities")
    def get_capabilities() -> dict[str, Any]:
        return {"render_backend": backend, "script_generation": backend == "github" and cloud_scripting}

    @app.get("/api/jobs")
    def list_jobs() -> dict[str, Any]:
        jobs = db.list_jobs()
        for j in jobs:
            pf = Path(j["job_dir"]) / "render_progress.txt"
            if pf.is_file():
                try:
                    j["render_progress"] = int(pf.read_text(encoding="utf-8").strip() or "0")
                except Exception as exc:
                    logger.warning("Invalid render_progress.txt for %s: %s", j["id"], exc)
                    j["render_progress"] = 0
            else:
                j["render_progress"] = 100 if j["status"] == "done" else 0
            nf = Path(j["job_dir"]) / "stage_note.txt"
            j["stage_note"] = nf.read_text(encoding="utf-8").strip() if nf.is_file() else ""
        return {"jobs": jobs}

    @app.post("/api/jobs")
    async def create_job(
        idea: str = Form(...),
        mode: str = Form("auto"),
        plan_only: bool = Form(False),
        caption_style: str = Form("classic-pill"),
        background_choice: str = Form("auto"),
        music_choice: str = Form("auto"),
        caption_language: str = Form("en"),
        headline_language: str = Form("en"),
        voice_speed: float = Form(1.0),
        aspect_ratio: str = Form("9:16"),
        avatar_pos: str = Form("top-left"),
        card_scale: float = Form(1.0),
        format_id: str = Form("auto"),
        creator_take: str = Form(""),
        sources: str = Form(""),
        visual_style: str = Form("classic"),
        photo: UploadFile | None = File(None),
        bg_photo: UploadFile | None = File(None),
    ) -> JSONResponse:
        import shutil as _shutil

        if not idea.strip():
            raise HTTPException(status_code=400, detail="Idea cannot be empty.")
        if not creator_take.strip():
            raise HTTPException(
                status_code=400,
                detail="Please enter 1–2 lines of your own take or worked example before generating.",
            )

        if backend == "github":
            if sum(len(value.encode("utf-8")) for value in (idea, creator_take, sources)) > 50000:
                raise HTTPException(status_code=400, detail="The script, take and sources together must be under 50 KB for GitHub Actions.")
            if visual_style != "animated":
                raise HTTPException(status_code=400, detail="GitHub cloud rendering currently supports 2D animation with a complete script only; classic mode is unavailable.")
            if len(idea.split()) < 40 and not cloud_scripting:
                raise HTTPException(status_code=400, detail="A short idea needs a configured cloud script provider; otherwise enter at least 40 words.")
            if music_choice != "none" or photo is not None or bg_photo is not None:
                raise HTTPException(status_code=400, detail="GitHub cloud rendering currently supports voice and automatic sound effects only; music and uploaded images are unavailable.")

        settings = db.get_settings()
        default_photo = Path(settings.get("default_photo_path") or "")
        if visual_style not in ("animated", "classic"):
            raise HTTPException(status_code=400, detail="Unknown video style.")
        if visual_style == "animated":
            if aspect_ratio != "9:16":
                raise HTTPException(status_code=400, detail="The 2D animated style currently supports 9:16 video only.")
            avatar_pos = "none"
            caption_language = "en"
            headline_language = "en"
        faceless = (avatar_pos or "").strip().lower() == "none"
        if not faceless and photo is None and not default_photo.is_file():
            raise HTTPException(
                status_code=400,
                detail="Please upload a portrait photo or save a default photo in Settings.",
            )

        clean_bg = "custom" if bg_photo is not None else (background_choice or "auto")
        job = db.create_job(
            idea=idea,
            photo_path="",
            outputs_root=outputs_jobs_dir,
            mode=mode,
            plan_only=plan_only,
            caption_style=caption_style,
            background_choice=clean_bg,
            music_choice=music_choice,
            caption_language=caption_language,
            headline_language=headline_language,
            voice_speed=voice_speed,
            aspect_ratio=aspect_ratio,
            avatar_pos=avatar_pos,
            card_scale=card_scale,
            format_id=format_id,
            creator_take=creator_take,
            sources=sources,
            visual_style=visual_style,
        )
        job_dir = Path(job["job_dir"])
        max_upload_bytes = 15 * 1024 * 1024
        if bg_photo is not None:
            bext = Path(bg_photo.filename or "bg.jpg").suffix.lower() or ".jpg"
            if bext not in (".jpg", ".jpeg", ".png", ".webp"):
                bext = ".jpg"
            bg_bytes = await bg_photo.read()
            if len(bg_bytes) > max_upload_bytes:
                db.delete_job(job["id"])
                raise HTTPException(status_code=400, detail="Background image exceeds 15 MB limit.")
            (job_dir / f"bg_custom{bext}").write_bytes(bg_bytes)
        if photo is not None:
            ext = Path(photo.filename or "photo.jpg").suffix.lower() or ".jpg"
            if ext not in (".jpg", ".jpeg", ".png", ".webp"):
                ext = ".jpg"
            photo_bytes = await photo.read()
            if len(photo_bytes) > max_upload_bytes:
                db.delete_job(job["id"])
                raise HTTPException(status_code=400, detail="Portrait photo exceeds 15 MB limit.")
            photo_dest = job_dir / f"input_photo{ext}"
            photo_dest.write_bytes(photo_bytes)
        else:
            if not faceless and default_photo.is_file():
                ext = default_photo.suffix.lower() or ".jpg"
                photo_dest = job_dir / f"input_photo{ext}"
                _shutil.copy2(default_photo, photo_dest)
            else:
                photo_dest = None

        if photo_dest is not None:
            try:
                photo_info = validate_uploaded_photo(photo_dest)
            except Exception as exc:
                db.delete_job(job["id"])
                raise HTTPException(status_code=400, detail=str(exc))
            updated = db.update_job(job["id"], photo_path=str(photo_dest))
        else:
            photo_info = {"faceless": True}
            updated = db.update_job(job["id"], photo_path="")
        return JSONResponse({"job": updated, "photo_info": photo_info})

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job(job_id: str) -> dict[str, Any]:
        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        updated = db.retry_job(job_id)
        return {"job": updated}

    @app.post("/api/jobs/{job_id}/rerender")
    def rerender_job(job_id: str) -> dict[str, Any]:
        require_local_backend()
        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        vid_p = Path(job["job_dir"]) / "video.mp4"
        if vid_p.is_file():
            vid_p.unlink(missing_ok=True)
        updated = db.update_job(
            job_id,
            last_completed_stage="cutout",
            status="queued",
            error="",
            video_path="",
        )
        return {"job": updated}

    @app.delete("/api/jobs/{job_id}")
    def delete_job(job_id: str) -> dict[str, Any]:
        if backend == "github":
            job = db.get_job(job_id)
            if job and job.get("status") in ("queued", "script", "voice", "cutout", "render"):
                raise HTTPException(status_code=400, detail="Wait for the GitHub render to finish before deleting this job; cancellation is not yet supported.")
        ok = db.delete_job(job_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Job not found.")
        return {"deleted": True, "id": job_id}

    @app.get("/api/jobs/{job_id}/video")
    def download_video(job_id: str, request: Request, download: bool = False):
        job = db.get_job(job_id)
        if job:
            restore_job_files(job, ["video.mp4"])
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
        if job:
            restore_job_files(job, ["metadata.txt"])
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
        restore_job_files(job, ["script.json"])
        sp = Path(job["job_dir"]) / "script.json"
        if not sp.is_file():
            raise HTTPException(status_code=404, detail="Script not generated yet.")
        return _json.loads(sp.read_text(encoding="utf-8"))

    @app.put("/api/jobs/{job_id}/script")
    def update_job_script(job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        import json as _json

        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        if backend == "github" and job.get("status") != "planned":
            raise HTTPException(status_code=400, detail="Only planned cloud scripts can be edited.")
        restore_job_files(job, ["script.json"])
        sp = Path(job["job_dir"]) / "script.json"
        if not sp.is_file():
            raise HTTPException(status_code=404, detail="Script not generated yet.")
        sb = _json.loads(sp.read_text(encoding="utf-8"))
        incoming_scenes = {str(s.get("id")): s for s in (payload.get("scenes") or []) if s.get("id")}
        for s in sb.get("scenes", []):
            patch = incoming_scenes.get(str(s.get("id")))
            if patch:
                for key in ("english_caption", "english_text", "telugu_text", "voice_text"):
                    if key in patch and isinstance(patch[key], str) and patch[key].strip():
                        s[key] = patch[key].strip()

        from src.script.schema import Storyboard
        from src.script.validators import validate_hook_and_compliance, validate_indian_number_format

        try:
            validated_sb = Storyboard.model_validate(sb)
            for sc in validated_sb.scenes:
                validate_indian_number_format(sc.english_text)
            if validated_sb.format_id != "user-script":
                validate_hook_and_compliance(validated_sb)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Script validation failed: {exc}")

        if backend == "github":
            narration = " ".join(sc.english_text for sc in validated_sb.scenes)
            if len(narration.split()) < 40:
                raise HTTPException(status_code=400, detail="The complete narration must contain at least 40 words.")
            db.update_job(job_id, idea=narration)

        sp.write_text(_json.dumps(sb, indent=2, ensure_ascii=False), encoding="utf-8")
        if hasattr(db, "store_files"):
            db.store_files(job_id, sp.parent, ["script.json"])
        return sb

    @app.post("/api/jobs/{job_id}/approve")
    def approve_job_plan(job_id: str) -> dict[str, Any]:
        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        if backend == "github" and job.get("status") != "planned":
            raise HTTPException(status_code=400, detail="Only planned cloud scripts can be approved.")
        if backend == "github":
            if hasattr(db, "delete_stored_file"):
                db.delete_stored_file(job_id, "cloud-request.json")
            (Path(job["job_dir"]) / "cloud-request.json").unlink(missing_ok=True)
        updated = db.update_job(job_id, plan_only=0, status="queued", error="")
        return {"job": updated}

    @app.get("/api/jobs/{job_id}/audio")
    def get_job_audio(job_id: str) -> FileResponse:
        job = db.get_job(job_id)
        if job:
            restore_job_files(job, ["voice_mix.wav"])
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        jdir = Path(job["job_dir"])
        for fname in ("voice_mix.wav", "voice_stem.wav"):
            p = jdir / fname
            if p.is_file():
                return FileResponse(p, media_type="audio/wav")
        raise HTTPException(status_code=404, detail="Audio not generated yet.")

    @app.get("/api/openverse/search")
    def openverse_search(q: str) -> dict[str, Any]:
        import httpx as _httpx

        query = q.strip()
        if not query:
            return {"results": []}
        try:
            with _httpx.Client(timeout=12.0, headers={"User-Agent": "FinReelLocalStudio/1.0"}) as cli:
                resp = cli.get(
                    "https://api.openverse.org/v1/images/",
                    params={"q": query, "license_type": "commercial", "category": "photograph", "page_size": 8},
                )
                if resp.status_code != 200:
                    return {"results": []}
                items = []
                for it in resp.json().get("results") or []:
                    if str(it.get("license", "")).lower() not in {"cc0", "pdm", "by"}:
                        continue
                    from src.vision.online_images import _has_people_or_logo_metadata

                    if _has_people_or_logo_metadata(it):
                        continue
                    url = it.get("url") or it.get("thumbnail")
                    if not url:
                        continue
                    items.append({
                        "title": str(it.get("title") or query),
                        "url": str(url),
                        "thumbnail": str(it.get("thumbnail") or url),
                        "creator": str(it.get("creator") or "Openverse Contributor"),
                        "license": str(it.get("license") or "").upper(),
                    })
                return {"results": items[:8]}
        except Exception as exc:
            logger.warning("Openverse image search failed for '%s': %s", query, redact_secrets(str(exc)))
            return {"results": []}

    @app.post("/api/jobs/{job_id}/beats/{beat_idx}/swap-image")
    def swap_beat_image(job_id: str, beat_idx: int, payload: dict[str, Any]) -> dict[str, Any]:
        require_local_backend()
        import ipaddress as _ipaddr
        import json as _json
        import socket as _socket
        from urllib.parse import urlparse as _urlparse
        import httpx as _httpx

        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        sp = Path(job["job_dir"]) / "sync.json"
        if not sp.is_file():
            raise HTTPException(status_code=404, detail="Sync timeline not ready.")
        img_url = str(payload.get("url") or "").strip()
        slot = int(payload.get("slot") or 0)
        parsed = _urlparse(img_url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise HTTPException(status_code=400, detail="Invalid image URL.")

        try:
            infos = _socket.getaddrinfo(parsed.hostname, None)
            for info in infos:
                ip_obj = _ipaddr.ip_address(info[4][0])
                if (
                    ip_obj.is_private
                    or ip_obj.is_loopback
                    or ip_obj.is_link_local
                    or ip_obj.is_reserved
                    or ip_obj.is_multicast
                ):
                    raise HTTPException(status_code=400, detail="Blocked private or internal image URL.")
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Cannot resolve image host: {exc}")

        sync_data = _json.loads(sp.read_text(encoding="utf-8"))
        beats = sync_data.get("beats") or []
        if beat_idx < 0 or beat_idx >= len(beats):
            raise HTTPException(status_code=404, detail="Beat not found.")

        with _httpx.Client(timeout=15.0, follow_redirects=False, headers={"User-Agent": "FinReelLocalStudio/1.0"}) as cli:
            r = cli.get(img_url)
            if r.status_code != 200 or len(r.content) < 2000 or len(r.content) > 10 * 1024 * 1024:
                raise HTTPException(status_code=400, detail="Failed to download selected image.")
            ctype = (r.headers.get("content-type") or "").lower()
            if ctype and not ctype.startswith("image/"):
                raise HTTPException(status_code=400, detail="URL did not return an image.")
        local_name = f"prod_swap_{beat_idx}_{slot}.jpg"
        (Path(job["job_dir"]) / local_name).write_bytes(r.content)
        pub_name = f"job_{job_id}_{local_name}"

        bdata = beats[beat_idx].setdefault("data", {})
        if slot == 0:
            bdata["imageSrc"] = pub_name
        else:
            extras = list(bdata.get("extraImages") or [])
            while len(extras) < slot:
                extras.append(pub_name)
            extras[slot - 1] = pub_name
            bdata["extraImages"] = extras
        sp.write_text(_json.dumps(sync_data, indent=2, ensure_ascii=False), encoding="utf-8")
        return {"sync": sync_data, "asset": pub_name}

    @app.get("/api/jobs/{job_id}/sync")
    def get_job_sync(job_id: str) -> dict[str, Any]:
        import json as _json

        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        restore_job_files(job, ["sync.json"])
        sp = Path(job["job_dir"]) / "sync.json"
        if not sp.is_file():
            raise HTTPException(status_code=404, detail="Sync timeline not generated yet.")
        return _json.loads(sp.read_text(encoding="utf-8"))

    @app.get("/api/jobs/{job_id}/credits")
    def get_job_credits(job_id: str) -> dict[str, Any]:
        import json as _json

        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        restore_job_files(job, ["cutout_meta.json"])
        cp = Path(job["job_dir"]) / "cutout_meta.json"
        if not cp.is_file():
            return {"online_credits": [], "bg_attribution": None}
        return _json.loads(cp.read_text(encoding="utf-8"))

    @app.get("/api/jobs/{job_id}/assets/{filename}")
    def get_job_asset(job_id: str, filename: str) -> FileResponse:
        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        safe_name = Path(filename).name
        if safe_name != filename or Path(safe_name).suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            raise HTTPException(status_code=400, detail="Invalid asset filename.")
        # Strip Remotion public prefix 'job_<id>_' if passed from sync.json
        prefix = f"job_{job_id}_"
        disk_name = safe_name[len(prefix) :] if safe_name.startswith(prefix) else safe_name
        asset_path = (Path(job["job_dir"]) / disk_name).resolve()
        if not asset_path.is_file() or asset_path.parent != Path(job["job_dir"]).resolve():
            raise HTTPException(status_code=404, detail="Asset not found.")
        media_type = "image/png" if asset_path.suffix.lower() == ".png" else "image/jpeg"
        return FileResponse(asset_path, media_type=media_type)

    @app.get("/api/jobs/{job_id}/cover")
    def export_job_cover(job_id: str) -> FileResponse:
        import subprocess as _sub

        job = db.get_job(job_id)
        if job:
            restore_job_files(job, ["video.mp4"])
        if not job or not job.get("video_path") or not Path(job["video_path"]).is_file():
            raise HTTPException(status_code=404, detail="Completed video not found.")
        vid_p = Path(job["video_path"])
        cover_p = Path(job["job_dir"]) / "cover.png"
        if not cover_p.is_file():
            _sub.run(
                ["ffmpeg", "-y", "-ss", "1.2", "-i", str(vid_p), "-frames:v", "1", str(cover_p)],
                capture_output=True,
                check=True,
            )
        return FileResponse(
            cover_p,
            media_type="image/png",
            headers={"Content-Disposition": f'attachment; filename="{job_id}_cover.png"'},
        )

    @app.get("/api/backgrounds")
    def list_backgrounds() -> dict[str, Any]:
        bg_dir = Path("assets/backgrounds")
        if not bg_dir.is_dir():
            return {"backgrounds": []}
        items = [
            {"name": p.name, "url": f"/api/backgrounds/{p.name}"}
            for p in sorted(bg_dir.iterdir())
            if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        ]
        return {"backgrounds": items}

    @app.get("/api/backgrounds/{filename}")
    def get_background_file(filename: str) -> FileResponse:
        bg_dir = Path("assets/backgrounds").resolve()
        safe = Path(filename).name
        if safe != filename or Path(safe).suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            raise HTTPException(status_code=400, detail="Invalid background filename.")
        p = (bg_dir / safe).resolve()
        if not p.is_file() or p.parent != bg_dir:
            raise HTTPException(status_code=404, detail="Background not found.")
        return FileResponse(p, media_type="image/png" if p.suffix.lower() == ".png" else "image/jpeg")

    @app.get("/api/music")
    def list_music_tracks() -> dict[str, Any]:
        from src.voice.audio_library import load_licensed_library

        music_dir = Path(db.get_settings().get("music_dir") or "music")
        tracks, _ = load_licensed_library(music_dir)
        items = [
            {"name": t.audio_path.name, "title": t.title, "url": f"/api/music/{t.audio_path.name}"}
            for t in tracks if "youtube" in t.platforms_allowed
        ]
        return {"tracks": items}

    @app.get("/api/music/{filename}")
    def get_music_file(filename: str) -> FileResponse:
        music_dir = Path(db.get_settings().get("music_dir") or "music").resolve()
        safe = Path(filename).name
        if safe != filename or Path(safe).suffix.lower() not in {".wav", ".mp3", ".ogg"}:
            raise HTTPException(status_code=400, detail="Invalid music filename.")
        p = (music_dir / safe).resolve()
        if not p.is_file() or p.parent != music_dir:
            raise HTTPException(status_code=404, detail="Music track not found.")
        media = "audio/mpeg" if p.suffix.lower() == ".mp3" else "audio/wav"
        return FileResponse(p, media_type=media)

    @app.get("/api/sfx")
    def list_sfx() -> dict[str, Any]:
        return {
            "sfx": [
                {"id": "", "label": "Auto"},
                {"id": "whoosh", "label": "Whoosh"},
                {"id": "swipe", "label": "Swipe"},
                {"id": "pop", "label": "Pop"},
                {"id": "riser", "label": "Riser"},
                {"id": "tick", "label": "Tick"},
                {"id": "sting", "label": "Sting"},
            ]
        }

    @app.get("/api/sfx/{kind}")
    def get_sfx_preview(kind: str) -> FileResponse:
        from src.voice.sfx import ensure_procedural_sfx_cache

        clean = kind.strip().lower()
        if clean not in {"whoosh", "swipe", "pop", "riser", "tick", "sting"}:
            raise HTTPException(status_code=404, detail="Unknown SFX kind.")
        proc = ensure_procedural_sfx_cache("caches/sfx")
        if clean in proc and proc[clean].is_file():
            return FileResponse(proc[clean], media_type="audio/wav")
        raise HTTPException(status_code=404, detail="SFX file not found.")

    @app.post("/api/jobs/{job_id}/beats/{beat_idx}/fx")
    def update_beat_fx(job_id: str, beat_idx: int, payload: dict[str, Any]) -> dict[str, Any]:
        require_local_backend()
        import json as _json

        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        sp = Path(job["job_dir"]) / "sync.json"
        if not sp.is_file():
            raise HTTPException(status_code=404, detail="Sync timeline not ready.")
        sync_data = _json.loads(sp.read_text(encoding="utf-8"))
        beats = sync_data.get("beats") or []
        if beat_idx < 0 or beat_idx >= len(beats):
            raise HTTPException(status_code=404, detail="Beat not found.")
        if "sticker" in payload:
            beats[beat_idx]["sticker"] = str(payload["sticker"] or "")
        if "sfx" in payload:
            beats[beat_idx]["sfx"] = str(payload["sfx"] or "")
        sp.write_text(_json.dumps(sync_data, indent=2, ensure_ascii=False), encoding="utf-8")

        # Re-mix SFX if custom sfx was updated and voice_stem exists
        jdir = Path(job["job_dir"])
        stem_wav = jdir / "voice_stem.wav"
        if "sfx" in payload and stem_wav.is_file():
            from src.voice.music_sync import mix_voice_music_sfx
            from src.voice.sfx import render_sfx_track

            sfx_events = []
            for b in beats:
                custom_sfx = b.get("sfx")
                if custom_sfx:
                    sfx_events.append((float(b["startFrame"]) / 30.0, str(custom_sfx)))
                elif b.get("transitionIn"):
                    t_type = b["transitionIn"]
                    kind = "whoosh" if t_type in ("zoom-through", "push", "iris") else ("swipe" if t_type in ("wipe", "flip") else "pop")
                    sfx_events.append((float(b["startFrame"]) / 30.0, kind))
            sfx_wav = jdir / "sfx.wav"
            render_sfx_track(
                float(sync_data.get("total_seconds") or 45.0),
                sfx_events,
                voice_peak_dbfs=-3.0,
                out_wav_path=sfx_wav,
            )
            mix_voice_music_sfx(stem_wav, jdir / "voice_mix.wav", sfx_wav=sfx_wav)
        return {"sync": sync_data}

    @app.get("/api/settings")
    def get_settings() -> dict[str, str]:
        return db.get_settings()

    @app.post("/api/settings")
    def update_settings(payload: SettingsUpdate) -> dict[str, str]:
        if backend == "github":
            if payload.gemini_api_key.strip() or str(payload.allow_ai_images).lower() in ("true", "1", "yes"):
                raise HTTPException(status_code=400, detail="Cloud provider keys must be configured as GitHub Actions secrets; AI images are unavailable.")
            return db.update_settings({
                "channel_name": payload.channel_name.strip() or "@FinReelTelugu",
                "disclaimer_text": payload.disclaimer_text.strip() or "Educational only, not investment advice",
            })
        for field_name, dir_val in (("voice_ref_dir", payload.voice_ref_dir), ("music_dir", payload.music_dir)):
            clean_dir = dir_val.strip()
            if not clean_dir or ".." in Path(clean_dir).parts:
                raise HTTPException(status_code=400, detail=f"Invalid {field_name} path.")
        def _set_env_var(k: str, v: str) -> None:
            if "\n" in v or "\r" in v:
                raise HTTPException(status_code=400, detail=f"Invalid {k} value.")
            os.environ[k] = v
            env_p = Path(".env")
            lines = env_p.read_text(encoding="utf-8").splitlines() if env_p.is_file() else []
            updated_lines = [ln for ln in lines if not ln.strip().startswith(f"{k}=")]
            updated_lines.append(f"{k}={v}")
            env_p.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")

        if payload.gemini_api_key.strip():
            _set_env_var("GEMINI_API_KEY", payload.gemini_api_key.strip())
        return db.update_settings(
            {
                "voice_ref_dir": payload.voice_ref_dir,
                "music_dir": payload.music_dir,
                "channel_name": payload.channel_name or "@FinReelTelugu",
                "disclaimer_text": payload.disclaimer_text or "Educational only, not investment advice",
                "allow_ai_images": "true" if str(payload.allow_ai_images).lower() in ("true", "1", "yes") else "false",
            }
        )

    @app.post("/api/settings/default-photo")
    async def upload_default_photo(photo: UploadFile = File(...)) -> dict[str, Any]:
        require_local_backend()
        ext = Path(photo.filename or "portrait.jpg").suffix.lower() or ".jpg"
        if ext not in (".jpg", ".jpeg", ".png", ".webp"):
            ext = ".jpg"
        dest = Path(db.db_path).parent / f"default_portrait{ext}"
        dest.write_bytes(await photo.read())
        try:
            info = validate_uploaded_photo(dest)
        except Exception as exc:
            dest.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=str(exc))
        settings = db.update_settings({"default_photo_path": str(dest)})
        return {"settings": settings, "photo_info": info}

    @app.get("/api/settings/default-photo")
    def get_default_photo() -> FileResponse:
        p = Path(db.get_settings().get("default_photo_path") or "")
        if not p.is_file():
            raise HTTPException(status_code=404, detail="No default portrait saved.")
        media = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
        return FileResponse(p, media_type=media)

    @app.get("/api/disk")
    def disk_usage() -> dict[str, Any]:
        return get_outputs_disk_usage(outputs_base_dir)

    @app.post("/api/disk/cleanup")
    def disk_cleanup() -> dict[str, Any]:
        require_local_backend()
        active = {
            j["id"]
            for j in db.list_jobs()
            if j["status"] in ("queued", "script", "voice", "cutout", "render")
        }
        res = cleanup_old_renders(outputs_base_dir, active_job_ids=active, keep_latest=3)
        for jid in res.get("deleted_job_ids", []):
            if db.get_job(jid):
                db.update_job(jid, video_path="", metadata_path="", error="Render cleaned up to free disk")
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
    host = (os.environ.get("FINREEL_HOST") or "127.0.0.1").strip()
    is_remote = host not in ("127.0.0.1", "localhost", "::1")
    if is_remote and os.environ.get("FINREEL_RENDER_BACKEND", "local").strip().lower() == "github":
        if len(os.environ.get("FINREEL_BASIC_PASSWORD", "")) < 16:
            raise RuntimeError("A FINREEL_BASIC_PASSWORD of at least 16 characters is required for a remotely bound cloud Studio.")
        if not os.environ.get("FINREEL_DATABASE_URL", "").strip():
            raise RuntimeError("FINREEL_DATABASE_URL is required for a remotely bound cloud Studio.")
    if is_remote and not (os.environ.get("FINREEL_ACCESS_TOKEN") or "").strip() and not os.environ.get("FINREEL_BASIC_PASSWORD"):
        raise RuntimeError("FINREEL_ACCESS_TOKEN or FINREEL_BASIC_PASSWORD must be set when binding FinReel outside localhost.")
    port = int(os.environ.get("FINREEL_APP_PORT") or os.environ.get("PORT") or "8000")
    app = create_app()
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
