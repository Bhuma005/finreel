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
