import json
from pathlib import Path

import pytest

from scripts import cloud_render


def test_complete_script_is_preserved_with_provider_key(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    narration = " ".join(["A patient saver prepares for unexpected expenses."] * 8)
    monkeypatch.setenv("FINREEL_SCRIPT", narration)
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    monkeypatch.setenv("FINREEL_VOICE_SPEED", "0.9")
    monkeypatch.setenv("FINREEL_SOURCES", "Source A, Source B")
    monkeypatch.setenv("FINREEL_REQUEST_ID", "test_123")
    stages = []
    monkeypatch.setattr(cloud_render, "default_stage_runner", lambda stage, job, settings: stages.append((stage, job)))
    cloud_render.main()
    data = json.loads(Path("outputs/cloud-sample/script.json").read_text(encoding="utf-8"))
    assert " ".join(scene["voice_text"] for scene in data["scenes"]) == narration
    assert data["sources"] == ["Source A", "Source B"]
    assert [s for s, _ in stages] == ["voice", "cutout", "render"]
    assert stages[0][1]["voice_speed"] == 0.9
    result = json.loads(Path("outputs/cloud-sample/result.json").read_text(encoding="utf-8"))
    assert result["request_id"] == "test_123"
    assert result["status"] == "done"


def test_failed_stage_is_recorded_without_leaking_exception(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FINREEL_SCRIPT", "A complete financial story. " * 12)
    def fail(stage, job, settings):
        raise RuntimeError("private exception text")
    monkeypatch.setattr(cloud_render, "default_stage_runner", fail)
    with pytest.raises(RuntimeError):
        cloud_render.main()
    result = json.loads(Path("outputs/cloud-sample/result.json").read_text(encoding="utf-8"))
    assert result == {"request_id": "manual", "status": "failed", "stage": "voice"}


def test_invalid_speed_is_rejected(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FINREEL_SCRIPT", "word " * 40)
    monkeypatch.setenv("FINREEL_VOICE_SPEED", "2")
    with pytest.raises(ValueError, match="Voice speed"):
        cloud_render.main()


def test_short_idea_can_produce_plan_with_configured_provider(tmp_path, monkeypatch):
    from src.script.local_script import build_local_storyboard
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FINREEL_SCRIPT", "Why save for emergencies?")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setenv("FINREEL_PLAN_ONLY", "true")
    def fake_provider(stage, job, settings):
        assert stage == "script"
        plan = build_local_storyboard("Saving for unexpected costs helps families plan. " * 8)
        (Path(job["job_dir"]) / "script.json").write_text(plan.model_dump_json(), encoding="utf-8")
    monkeypatch.setattr(cloud_render, "default_stage_runner", fake_provider)
    cloud_render.main()
    result = json.loads(Path("outputs/cloud-sample/result.json").read_text(encoding="utf-8"))
    assert result["status"] == "planned"
    assert not Path("outputs/cloud-sample/video.mp4").exists()


def test_private_render_loads_and_stores_only_through_database(tmp_path, monkeypatch, capsys):
    from src.app import postgres_db
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FINREEL_PRIVATE_JOB_ID", "job_123")
    monkeypatch.setenv("FINREEL_REQUEST_ID", "req_123")
    monkeypatch.setenv("FINREEL_DATABASE_URL", "postgresql://test")
    monkeypatch.delenv("FINREEL_PLAN_ONLY", raising=False)
    private_text = "A private story about saving money. " * 10
    class FakeDB:
        saved = {}
        def __init__(self, dsn): pass
        def get_job(self, job_id):
            return {"idea": private_text, "plan_only": 0, "voice_speed": 1.0, "creator_take": "private take", "sources": "private source"}
        def get_settings(self): return {"channel_name": "@TestChannel"}
        def restore_files(self, job_id, directory, names):
            (directory / "cloud-request.json").write_text(json.dumps({"request_id": "req_123"}), encoding="utf-8")
        def store_files(self, job_id, directory, names):
            for name in names:
                if (directory / name).is_file(): self.saved[name] = (directory / name).read_bytes()
    monkeypatch.setattr(postgres_db, "PostgresJobDatabase", FakeDB)
    def fake_stage(stage, job, settings):
        assert settings["channel_name"] == "@TestChannel"
        if stage == "render": (Path(job["job_dir"]) / "video.mp4").write_bytes(b"video")
    monkeypatch.setattr(cloud_render, "default_stage_runner", fake_stage)
    cloud_render.main()
    assert FakeDB.saved["video.mp4"] == b"video"
    assert json.loads(FakeDB.saved["result.json"])["status"] == "done"
    assert private_text not in capsys.readouterr().out
