import json
from pathlib import Path

import httpx
from src.app.db import JobDatabase
from src.app.github_worker import GitHubWorker
from src.app.server import create_app
from fastapi.testclient import TestClient


def test_cloud_worker_dispatches_once_and_imports_matching_artifact(tmp_path):
    db = JobDatabase(tmp_path / "jobs.db")
    job = db.create_job("A financial story about an emergency fund. " * 10, "", outputs_root=tmp_path / "jobs", visual_style="animated", creator_take="Save for surprises")
    class FakeCloud:
        calls = 0
        request = ""
        def dispatch(self, request, *args):
            self.calls += 1
            self.request = request
        def find_run(self, request):
            assert request == self.request
            return {"id": 123, "status": "completed", "conclusion": "success"}
        def download_artifact(self, run_id, destination):
            assert run_id == 123
            for name in ("video.mp4", "metadata.txt", "script.json", "sync.json"):
                (destination / name).write_text("sample", encoding="utf-8")
            (destination / "result.json").write_text(json.dumps({"request_id": self.request, "status": "done"}), encoding="utf-8")
    cloud = FakeCloud()
    worker = GitHubWorker(db, cloud)
    assert worker.process_one_job()
    assert db.get_job(job["id"])["status"] == "render"
    assert worker.process_one_job()
    assert db.get_job(job["id"])["status"] == "done"
    assert Path(db.get_job(job["id"])["video_path"]).is_file()
    assert cloud.calls == 1


def test_unsupported_cloud_style_fails_without_dispatch(tmp_path):
    db = JobDatabase(tmp_path / "jobs.db")
    job = db.create_job("word " * 50, "", outputs_root=tmp_path / "jobs", visual_style="classic")
    class FakeCloud:
        def dispatch(self, *args):
            raise AssertionError("unsupported jobs should not dispatch")
    GitHubWorker(db, FakeCloud()).process_one_job()
    result = db.get_job(job["id"])
    assert result["status"] == "failed"
    assert "2D animation only" in result["error"]


def test_cloud_server_rejects_unsupported_modes_before_queueing(tmp_path, monkeypatch):
    monkeypatch.setenv("FINREEL_RENDER_BACKEND", "github")
    monkeypatch.setenv("FINREEL_GITHUB_REPO", "owner/repo")
    monkeypatch.setenv("FINREEL_GITHUB_TOKEN", "test-token")
    app = create_app(db_path=tmp_path / "jobs.db", outputs_root=tmp_path / "jobs", start_worker=False)
    client = TestClient(app)
    data = {"idea": "word " * 50, "creator_take": "A personal take", "visual_style": "classic", "music_choice": "none"}
    response = client.post("/api/jobs", data=data)
    assert response.status_code == 400
    assert not app.state.db.list_jobs()
    data["visual_style"] = "animated"
    response = client.post("/api/jobs", data=data)
    assert response.status_code == 200
    assert len(app.state.db.list_jobs()) == 1
    job_id = response.json()["job"]["id"]
    assert client.get("/api/capabilities").json() == {"render_backend": "github"}
    assert client.post(f"/api/jobs/{job_id}/rerender").status_code == 400
    assert client.put(f"/api/jobs/{job_id}/script", json={"scenes": []}).status_code == 400
    assert client.post(f"/api/jobs/{job_id}/beats/0/fx", json={"sfx": "pop"}).status_code == 400
    assert client.delete(f"/api/jobs/{job_id}").status_code == 400


def test_uncertain_dispatch_is_not_sent_twice(tmp_path):
    db = JobDatabase(tmp_path / "jobs.db")
    job = db.create_job("A financial story about saving. " * 10, "", outputs_root=tmp_path / "jobs", visual_style="animated")
    class TimedOutCloud:
        calls = 0
        def dispatch(self, *args):
            self.calls += 1
            raise httpx.ConnectTimeout("simulated timeout")
        def find_run(self, request):
            return None
    cloud = TimedOutCloud()
    worker = GitHubWorker(db, cloud)
    worker.process_one_job()
    assert db.get_job(job["id"])["status"] == "render"
    worker.process_one_job()
    assert cloud.calls == 1
