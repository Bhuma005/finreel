"""Postgres-backed job state and bounded private render-file storage.

The SQLite implementation remains the default. This adapter is intended for
one Studio process and a single GitHub worker; it is not a distributed queue.
"""
from __future__ import annotations

import threading
import uuid
from pathlib import Path

from src.app.db import JobDatabase


class _Connection:
    def __init__(self, dsn: str):
        import psycopg
        from psycopg.rows import dict_row
        self.connection = psycopg.connect(dsn, row_factory=dict_row, connect_timeout=15)

    def __enter__(self):
        self.connection.__enter__()
        return self

    def __exit__(self, *args):
        return self.connection.__exit__(*args)

    def execute(self, sql, params=()):
        return self.connection.execute(sql.replace("?", "%s"), params)

    def commit(self):
        self.connection.commit()


class PostgresJobDatabase(JobDatabase):
    MAX_FILE_BYTES = 64 * 1024 * 1024
    PERSISTED_FILES = {"cloud-request.json", "video.mp4", "metadata.txt", "script.json", "sync.json", "result.json", "timings.json", "voice_mix.wav", "cutout_meta.json"}

    def __init__(self, dsn: str):
        if not dsn.startswith(("postgresql://", "postgres://")):
            raise ValueError("A Postgres connection URL is required.")
        self.dsn = dsn
        self.db_path = Path("caches/postgres-compat.db")
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self):
        return _Connection(self.dsn)

    def _init_schema(self):
        with self._lock, self._connect() as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS jobs (
              id TEXT PRIMARY KEY, idea TEXT NOT NULL, mode TEXT NOT NULL DEFAULT 'auto',
              plan_only INTEGER NOT NULL DEFAULT 0, caption_style TEXT NOT NULL DEFAULT 'classic-pill',
              background_choice TEXT NOT NULL DEFAULT 'auto', music_choice TEXT NOT NULL DEFAULT 'auto',
              caption_language TEXT NOT NULL DEFAULT 'en', headline_language TEXT NOT NULL DEFAULT 'en',
              voice_speed REAL NOT NULL DEFAULT 1, aspect_ratio TEXT NOT NULL DEFAULT '9:16',
              avatar_pos TEXT NOT NULL DEFAULT 'none', card_scale REAL NOT NULL DEFAULT 1,
              format_id TEXT NOT NULL DEFAULT 'auto', creator_take TEXT NOT NULL DEFAULT '',
              sources TEXT NOT NULL DEFAULT '', visual_style TEXT NOT NULL DEFAULT 'animated',
              photo_path TEXT NOT NULL, status TEXT NOT NULL, last_completed_stage TEXT NOT NULL DEFAULT '',
              error TEXT NOT NULL DEFAULT '', job_dir TEXT NOT NULL, video_path TEXT NOT NULL DEFAULT '',
              metadata_path TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )""")
            conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            conn.execute("""CREATE TABLE IF NOT EXISTS job_files (
              job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
              name TEXT NOT NULL, content BYTEA NOT NULL, PRIMARY KEY(job_id, name)
            )""")
            for key, value in (("voice_ref_dir", "voice"), ("music_dir", "music"),
                               ("channel_name", "@FinReelTelugu"), ("default_photo_path", ""),
                               ("disclaimer_text", "Educational only, not investment advice"), ("allow_ai_images", "false")):
                conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO NOTHING", (key, value))
            conn.commit()

    def list_jobs(self):
        with self._lock, self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM jobs ORDER BY created_at DESC, id DESC").fetchall()]

    def next_pending_job(self):
        with self._lock, self._connect() as conn:
            row = conn.execute("""SELECT * FROM jobs WHERE status IN ('script','voice','cutout','render','queued')
                ORDER BY CASE WHEN status='queued' THEN 1 ELSE 0 END, created_at ASC, id ASC LIMIT 1""").fetchone()
        return dict(row) if row else None

    def store_files(self, job_id: str, directory: Path, names: list[str]):
        files = []
        for name in names:
            if name not in self.PERSISTED_FILES:
                raise ValueError("Unsupported stored file.")
            path = directory / name
            if not path.is_file():
                continue
            if path.stat().st_size > self.MAX_FILE_BYTES:
                raise ValueError("A render file is too large for Postgres storage.")
            files.append((job_id, name, path.read_bytes()))
        with self._lock, self._connect() as conn:
            for record in files:
                conn.execute("INSERT INTO job_files(job_id,name,content) VALUES (?,?,?) ON CONFLICT(job_id,name) DO UPDATE SET content=excluded.content", record)
            conn.commit()

    def restore_files(self, job_id: str, directory: Path, names: list[str]):
        directory.mkdir(parents=True, exist_ok=True)
        for name in names:
            if name not in self.PERSISTED_FILES:
                raise ValueError("Unsupported stored file.")
            dest = directory / name
            if dest.is_file():
                continue
            with self._lock, self._connect() as conn:
                row = conn.execute("SELECT content FROM job_files WHERE job_id=? AND name=?", (job_id, name)).fetchone()
            if row:
                tmp = dest.with_name(f"{dest.name}.{uuid.uuid4().hex}.restore")
                try:
                    tmp.write_bytes(bytes(row["content"]))
                    tmp.replace(dest)
                finally:
                    tmp.unlink(missing_ok=True)

    def delete_stored_file(self, job_id: str, name: str):
        if name not in self.PERSISTED_FILES:
            raise ValueError("Unsupported stored file.")
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM job_files WHERE job_id=? AND name=?", (job_id, name))
            conn.commit()
