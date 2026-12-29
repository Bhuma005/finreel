"""SQLite-backed sequential job queue with stage checkpoints and settings storage."""

from __future__ import annotations

import shutil
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

STAGES = ("script", "voice", "cutout", "render")
ACTIVE_OR_INTERRUPTED = ("script", "voice", "cutout", "render")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class JobDatabase:
    """Thread-safe SQLite store for FinReel jobs and app settings."""

    def __init__(self, db_path: Path | str = "caches/finreel_jobs.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    idea TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'auto',
                    plan_only INTEGER NOT NULL DEFAULT 0,
                    caption_style TEXT NOT NULL DEFAULT 'classic-pill',
                    background_choice TEXT NOT NULL DEFAULT 'auto',
                    music_choice TEXT NOT NULL DEFAULT 'auto',
                    caption_language TEXT NOT NULL DEFAULT 'en',
                    headline_language TEXT NOT NULL DEFAULT 'en',
                    voice_speed REAL NOT NULL DEFAULT 1.0,
                    aspect_ratio TEXT NOT NULL DEFAULT '9:16',
                    avatar_pos TEXT NOT NULL DEFAULT 'top-left',
                    card_scale REAL NOT NULL DEFAULT 1.0,
                    photo_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    last_completed_stage TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    job_dir TEXT NOT NULL,
                    video_path TEXT NOT NULL DEFAULT '',
                    metadata_path TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()}
            if "mode" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN mode TEXT NOT NULL DEFAULT 'auto'")
            if "plan_only" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN plan_only INTEGER NOT NULL DEFAULT 0")
            if "caption_style" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN caption_style TEXT NOT NULL DEFAULT 'classic-pill'")
            if "background_choice" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN background_choice TEXT NOT NULL DEFAULT 'auto'")
            if "music_choice" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN music_choice TEXT NOT NULL DEFAULT 'auto'")
            if "caption_language" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN caption_language TEXT NOT NULL DEFAULT 'en'")
            if "headline_language" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN headline_language TEXT NOT NULL DEFAULT 'en'")
            if "voice_speed" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN voice_speed REAL NOT NULL DEFAULT 1.0")
            if "aspect_ratio" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN aspect_ratio TEXT NOT NULL DEFAULT '9:16'")
            if "avatar_pos" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN avatar_pos TEXT NOT NULL DEFAULT 'top-left'")
            if "card_scale" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN card_scale REAL NOT NULL DEFAULT 1.0")
            if "format_id" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN format_id TEXT NOT NULL DEFAULT 'auto'")
            if "creator_take" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN creator_take TEXT NOT NULL DEFAULT ''")
            if "sources" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN sources TEXT NOT NULL DEFAULT ''")
            if "visual_style" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN visual_style TEXT NOT NULL DEFAULT 'classic'")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES ('voice_ref_dir', 'voice')"
            )
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES ('music_dir', 'music')"
            )
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES ('channel_name', '@FinReelTelugu')"
            )
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES ('default_photo_path', '')"
            )
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES ('disclaimer_text', 'Educational only, not investment advice')"
            )
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES ('allow_ai_images', 'false')"
            )
            conn.commit()

    def create_job(
        self,
        idea: str,
        photo_path: str,
        outputs_root: Path | str = "outputs/jobs",
        job_id: str | None = None,
        mode: str = "auto",
        plan_only: bool = False,
        caption_style: str = "classic-pill",
        background_choice: str = "auto",
        music_choice: str = "auto",
        caption_language: str = "en",
        headline_language: str = "en",
        voice_speed: float = 1.0,
        aspect_ratio: str = "9:16",
        avatar_pos: str = "top-left",
        card_scale: float = 1.0,
        format_id: str = "auto",
        creator_take: str = "",
        sources: str = "",
        visual_style: str = "classic",
    ) -> dict[str, Any]:
        jid = job_id or f"job_{uuid.uuid4().hex[:8]}"
        job_dir = Path(outputs_root) / jid
        job_dir.mkdir(parents=True, exist_ok=True)
        now = _now_iso()
        clean_mode = mode if mode in ("auto", "math", "story") else "auto"
        clean_cap = caption_style or "classic-pill"
        clean_bg = (background_choice or "auto").strip()
        clean_mus = (music_choice or "auto").strip()
        clean_cl = "te" if caption_language == "te" else "en"
        clean_hl = "te" if headline_language == "te" else "en"
        clean_spd = max(0.85, min(1.3, float(voice_speed or 1.0)))
        clean_ar = aspect_ratio if aspect_ratio in ("9:16", "16:9", "1:1") else "9:16"
        clean_av = avatar_pos if avatar_pos in ("top-left", "top-right", "none") else "top-left"
        clean_cs = max(0.85, min(1.12, float(card_scale or 1.0)))
        clean_fmt = (format_id or "auto").strip()
        clean_take = (creator_take or "").strip()
        clean_src = (sources or "").strip()
        clean_visual_style = visual_style if visual_style in ("animated", "classic") else "classic"
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (id, idea, mode, plan_only, caption_style, background_choice, music_choice, caption_language, headline_language, voice_speed, aspect_ratio, avatar_pos, card_scale, format_id, creator_take, sources, visual_style, photo_path, status, last_completed_stage, error, job_dir, video_path, metadata_path, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', '', '', ?, '', '', ?, ?)
                """,
                (jid, idea.strip(), clean_mode, 1 if plan_only else 0, clean_cap, clean_bg, clean_mus, clean_cl, clean_hl, clean_spd, clean_ar, clean_av, clean_cs, clean_fmt, clean_take, clean_src, clean_visual_style, str(photo_path), str(job_dir), now, now),
            )
            conn.commit()
        return self.get_job(jid)  # type: ignore[return-value]

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC, rowid DESC").fetchall()
        return [dict(r) for r in rows]

    def update_job(self, job_id: str, **fields: Any) -> dict[str, Any] | None:
        if not fields:
            return self.get_job(job_id)
        allowed = {
            "idea",
            "status",
            "last_completed_stage",
            "error",
            "video_path",
            "metadata_path",
            "photo_path",
            "plan_only",
            "caption_style",
            "background_choice",
            "aspect_ratio",
            "avatar_pos",
            "card_scale",
        }
        clean = {k: v for k, v in fields.items() if k in allowed}
        clean["updated_at"] = _now_iso()
        cols = ", ".join(f"{k} = ?" for k in clean)
        vals = list(clean.values()) + [job_id]
        with self._lock, self._connect() as conn:
            conn.execute(f"UPDATE jobs SET {cols} WHERE id = ?", vals)
            conn.commit()
        return self.get_job(job_id)

    def next_pending_job(self) -> dict[str, Any] | None:
        """Return an interrupted mid-run job first (resume!), otherwise the oldest queued job."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM jobs
                WHERE status IN ('script', 'voice', 'cutout', 'render')
                ORDER BY created_at ASC, rowid ASC
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                row = conn.execute(
                    """
                    SELECT * FROM jobs
                    WHERE status = 'queued'
                    ORDER BY created_at ASC, rowid ASC
                    LIMIT 1
                    """
                ).fetchone()
        return dict(row) if row else None

    def retry_job(self, job_id: str) -> dict[str, Any] | None:
        """Re-queue a failed job while keeping last_completed_stage so it resumes from cache."""
        return self.update_job(job_id, status="queued", error="")

    def delete_job(self, job_id: str) -> bool:
        job = self.get_job(job_id)
        if not job:
            return False
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
            conn.commit()
        job_dir = Path(job["job_dir"])
        if job_dir.exists():
            shutil.rmtree(job_dir, ignore_errors=True)
        return True

    def get_settings(self) -> dict[str, str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {str(r["key"]): str(r["value"]) for r in rows}

    def update_settings(self, updates: dict[str, str]) -> dict[str, str]:
        allowed = {
            "voice_ref_dir",
            "music_dir",
            "channel_name",
            "default_photo_path",
            "disclaimer_text",
            "allow_ai_images",
        }
        with self._lock, self._connect() as conn:
            for k, v in updates.items():
                if k in allowed:
                    conn.execute(
                        "INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (k, str(v).strip()),
                    )
            conn.commit()
        return self.get_settings()
