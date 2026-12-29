"""Optional live Postgres test; set FINREEL_TEST_DATABASE_URL to an isolated test DB."""
import os
import shutil
import uuid

import pytest
from fastapi.testclient import TestClient

from src.app.postgres_db import PostgresJobDatabase
from src.app.server import create_app


@pytest.mark.skipif(not os.environ.get("FINREEL_TEST_DATABASE_URL"), reason="No isolated Postgres test database configured")
def test_cloud_state_and_media_survive_local_directory_loss(tmp_path, monkeypatch):
    dsn = os.environ["FINREEL_TEST_DATABASE_URL"]
    monkeypatch.setenv("FINREEL_DATABASE_URL", dsn)
    monkeypatch.setenv("FINREEL_RENDER_BACKEND", "github")
    monkeypatch.setenv("FINREEL_GITHUB_REPO", "test/repo")
    monkeypatch.setenv("FINREEL_GITHUB_TOKEN", "test-only-token")
    db = PostgresJobDatabase(dsn)
    jid = "test_" + uuid.uuid4().hex
    job = db.create_job("A complete financial story. " * 12, "", outputs_root=tmp_path, job_id=jid, visual_style="animated")
    try:
        directory = tmp_path / jid
        for name in ("video.mp4", "voice_mix.wav", "metadata.txt", "script.json", "sync.json", "cloud-request.json"):
            (directory / name).write_bytes(b"test-data")
        db.store_files(jid, directory, ["video.mp4", "voice_mix.wav", "metadata.txt", "script.json", "sync.json", "cloud-request.json"])
        db.update_job(jid, status="done", video_path=str(directory / "video.mp4"), metadata_path=str(directory / "metadata.txt"))
        shutil.rmtree(directory)
        app = create_app(outputs_root=tmp_path, start_worker=False)
        client = TestClient(app)
        assert client.get(f"/api/jobs/{jid}/video").content == b"test-data"
        assert client.get(f"/api/jobs/{jid}/audio").content == b"test-data"
        assert client.get(f"/api/jobs/{jid}/metadata").content == b"test-data"
        db.restore_files(jid, directory, ["cloud-request.json"])
        assert (directory / "cloud-request.json").read_bytes() == b"test-data"
    finally:
        db.delete_job(jid)
