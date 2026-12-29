"""Phase 5 tests: 3-job sequential queue order, kill mid-job & resume from cache, photo/LLM safety, disk cleanup."""

from __future__ import annotations

import io
import sys
import threading
import time
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.app.db import JobDatabase
from src.app.server import create_app
from src.app.worker import JobWorker


def test_visual_sentence_id_groups_only_split_suffixes():
    from src.app.worker import _visual_sentence_id

    assert _visual_sentence_id('s3_1_a') == 's3_1'
    assert _visual_sentence_id('s3_1_b') == 's3_1'
    assert _visual_sentence_id('s3_1') == 's3_1'


def test_basic_auth_protects_pages_and_media_and_requires_request_header(tmp_path, monkeypatch):
    monkeypatch.setenv("FINREEL_BASIC_PASSWORD", "example-private-pass")
    monkeypatch.delenv("FINREEL_ACCESS_TOKEN", raising=False)
    app = create_app(db_path=tmp_path / "jobs.db", outputs_root=tmp_path / "jobs", start_worker=False)
    client = TestClient(app)
    assert client.get("/").status_code == 401
    assert client.get("/api/jobs/missing/video").status_code == 401
    assert client.get("/", auth=("finreel", "wrong")).status_code == 401
    assert client.get("/", auth=("finreel", "example-private-pass")).status_code == 200
    assert client.get("/api/jobs", auth=("finreel", "example-private-pass")).status_code == 200
    assert client.delete("/api/jobs/missing", auth=("finreel", "example-private-pass")).status_code == 403
    assert client.delete("/api/jobs/missing", auth=("finreel", "example-private-pass"), headers={"X-FinReel-Request": "studio"}).status_code == 404


def test_swipe_sound_available_without_downloads(tmp_path: Path):
    from src.voice.sfx import render_sfx_track

    out, events = render_sfx_track(3.0, [(1.0, 'swipe')], -3.0, tmp_path / 'track.wav',
                                   sfx_dir=tmp_path / 'sfx', shortlist_dir=tmp_path / 'empty')
    assert out.is_file()
    assert len(events) == 1 and events[0].kind == 'swipe' and events[0].source == 'procedural'


def test_automatic_sfx_does_not_use_unverified_shortlist(tmp_path: Path, monkeypatch):
    import src.voice.sfx as sfx

    def unexpected(*args, **kwargs):
        raise AssertionError('automatic effects should not inspect external samples')

    monkeypatch.setattr(sfx, 'select_freesound_sfx', unexpected)
    _, events = sfx.render_sfx_track(3.0, [(1.0, 'whoosh')], -3.0, tmp_path / 'track.wav',
                                     sfx_dir=tmp_path / 'generated')
    assert events and events[0].source == 'procedural'


def test_sfx_preview_matches_automatic_procedural_effect(tmp_path: Path, monkeypatch):
    import src.voice.sfx as sfx

    monkeypatch.setattr(sfx, 'select_freesound_sfx', lambda *a, **k: (_ for _ in ()).throw(AssertionError('external sample selected')))
    app = create_app(db_path=tmp_path / 'jobs.db', outputs_root=tmp_path / 'jobs', start_worker=False)
    with TestClient(app) as client:
        response = client.get('/api/sfx/swipe')
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('audio/wav')


def test_music_list_requires_documented_youtube_rights(tmp_path: Path):
    import json

    music = tmp_path / 'music'
    music.mkdir()
    (music / 'undocumented.mp3').write_bytes(b'not used')
    (music / 'documented.mp3').write_bytes(b'not used')
    (music / 'documented.license.json').write_text(json.dumps({
        'title':'Documented', 'artist':'Test', 'source_url':'https://example.com',
        'license_name':'Test license', 'license_url':'https://example.com/license',
        'attribution_required':True, 'attribution_text':'Credit artist',
        'platforms_allowed':['youtube'], 'downloaded_on':'2026-01-01', 'bpm':90, 'mood':'calm',
    }), encoding='utf-8')
    app = create_app(db_path=tmp_path / 'jobs.db', outputs_root=tmp_path / 'jobs', start_worker=False)
    app.state.db.update_settings({'music_dir':str(music)})
    with TestClient(app) as client:
        names = [t['name'] for t in client.get('/api/music').json()['tracks']]
    assert names == ['documented.mp3']


def test_ai_illustration_setting_is_saved(tmp_path: Path):
    db = JobDatabase(tmp_path / 'jobs.db')
    assert db.update_settings({'allow_ai_images':'true'})['allow_ai_images'] == 'true'


def test_animated_job_needs_no_portrait_and_persists_style(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / 'jobs.db', outputs_root=tmp_path / 'jobs', start_worker=False)
    with TestClient(app) as client:
        response = client.post('/api/jobs', data={'idea': 'Emergency fund', 'creator_take': 'Save for repairs', 'visual_style': 'animated'})
        assert response.status_code == 200
        job = response.json()['job']
        assert job['visual_style'] == 'animated'
        assert job['avatar_pos'] == 'none'
        assert job['photo_path'] == ''
        wrong_ratio = client.post('/api/jobs', data={'idea': 'Emergency fund', 'creator_take': 'Save for repairs', 'visual_style': 'animated', 'aspect_ratio': '16:9'})
        assert wrong_ratio.status_code == 400


def _sharp_photo_bytes(w: int = 600, h: int = 600) -> bytes:
    rng = np.random.default_rng(7)
    arr = rng.integers(0, 255, size=(h, w, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def _blurry_photo_bytes(w: int = 600, h: int = 600) -> bytes:
    arr = np.full((h, w, 3), 128, dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def test_three_jobs_run_sequentially_in_order(tmp_path: Path) -> None:
    db = JobDatabase(tmp_path / "jobs.db")
    out_root = tmp_path / "outputs" / "jobs"
    execution_order: list[tuple[str, str]] = []
    active_lock = threading.Lock()
    concurrent = 0
    max_concurrent = 0

    def runner(stage: str, job: dict, _settings: dict) -> dict[str, str] | None:
        nonlocal concurrent, max_concurrent
        with active_lock:
            concurrent += 1
            max_concurrent = max(max_concurrent, concurrent)
        try:
            time.sleep(0.01)
            execution_order.append((job["id"], stage))
            jdir = Path(job["job_dir"])
            if stage == "script":
                (jdir / "script.json").write_text("{}", encoding="utf-8")
            elif stage == "voice":
                (jdir / "voice_mix.wav").write_bytes(b"wav")
                (jdir / "sync.json").write_text("{}", encoding="utf-8")
            elif stage == "cutout":
                (jdir / "cutout.png").write_bytes(b"png")
            elif stage == "render":
                (jdir / "video.mp4").write_bytes(b"mp4")
                (jdir / "metadata.txt").write_text("meta", encoding="utf-8")
        finally:
            with active_lock:
                concurrent -= 1
        return None

    for jid in ("j1", "j2", "j3"):
        db.create_job(f"Idea {jid}", "photo.png", outputs_root=out_root, job_id=jid)

    worker = JobWorker(db, stage_runner=runner, poll_interval_s=0.02)
    worker.start()
    try:
        deadline = time.time() + 5.0
        while time.time() < deadline:
            jobs = {j["id"]: j["status"] for j in db.list_jobs()}
            if all(jobs[k] == "done" for k in ("j1", "j2", "j3")):
                break
            time.sleep(0.02)
    finally:
        worker.stop()

    assert max_concurrent == 1
    assert execution_order == [
        ("j1", "script"), ("j1", "voice"), ("j1", "cutout"), ("j1", "render"),
        ("j2", "script"), ("j2", "voice"), ("j2", "cutout"), ("j2", "render"),
        ("j3", "script"), ("j3", "voice"), ("j3", "cutout"), ("j3", "render"),
    ]


def test_kill_mid_job_resumes_from_cache(tmp_path: Path) -> None:
    db_path = tmp_path / "jobs.db"
    out_root = tmp_path / "outputs" / "jobs"
    db1 = JobDatabase(db_path)
    job = db1.create_job("Resume test", "photo.png", outputs_root=out_root, job_id="j_resume")
    jdir = Path(job["job_dir"])

    # Simulate app killed mid-job after 'script' and 'voice' completed and cached
    (jdir / "script.json").write_text("{}", encoding="utf-8")
    (jdir / "voice_mix.wav").write_bytes(b"wav")
    (jdir / "sync.json").write_text("{}", encoding="utf-8")
    db1.update_job("j_resume", status="cutout", last_completed_stage="voice")

    # Restart app with fresh DB & worker
    db2 = JobDatabase(db_path)
    ran_stages: list[str] = []

    def runner(stage: str, j: dict, _settings: dict) -> dict[str, str] | None:
        ran_stages.append(stage)
        if stage == "cutout":
            (Path(j["job_dir"]) / "cutout.png").write_bytes(b"png")
        elif stage == "render":
            (Path(j["job_dir"]) / "video.mp4").write_bytes(b"mp4")
            (Path(j["job_dir"]) / "metadata.txt").write_text("meta", encoding="utf-8")
        return None

    worker2 = JobWorker(db2, stage_runner=runner, poll_interval_s=0.02)
    assert worker2.process_one_job() is True
    final_job = db2.get_job("j_resume")
    assert final_job is not None
    assert final_job["status"] == "done"
    assert ran_stages == ["cutout", "render"]


def test_api_photo_validation_llm_limit_settings_disk_and_cleanup(tmp_path: Path) -> None:
    def failing_then_ok_runner(stage: str, j: dict, _settings: dict) -> dict[str, str] | None:
        flag = Path(j["job_dir"]) / "failed_once"
        if stage == "script" and not flag.exists():
            flag.write_text("1", encoding="utf-8")
            raise RuntimeError("429 ResourceExhausted: quota exceeded")
        jdir = Path(j["job_dir"])
        if stage == "script":
            (jdir / "script.json").write_text("{}", encoding="utf-8")
        elif stage == "voice":
            (jdir / "voice_mix.wav").write_bytes(b"wav")
            (jdir / "sync.json").write_text("{}", encoding="utf-8")
        elif stage == "cutout":
            (jdir / "cutout.png").write_bytes(b"png")
        elif stage == "render":
            (jdir / "video.mp4").write_bytes(b"mp4-video-bytes")
            (jdir / "metadata.txt").write_text("Title: Test\n", encoding="utf-8")
        return None

    app = create_app(
        db_path=tmp_path / "app.db",
        outputs_root=tmp_path / "outputs" / "jobs",
        stage_runner=failing_then_ok_runner,
        start_worker=False,
    )
    client = TestClient(app)

    # Reject small photo
    r_small = client.post(
        "/api/jobs",
        data={"idea": "SIP vs RD", "creator_take": "My ₹5,000 SIP check"},
        files={"photo": ("small.png", _sharp_photo_bytes(200, 200), "image/png")},
    )
    assert r_small.status_code == 400
    assert "too small" in r_small.json()["detail"].lower()

    # Reject blurry photo
    r_blur = client.post(
        "/api/jobs",
        data={"idea": "SIP vs RD", "creator_take": "My ₹5,000 SIP check"},
        files={"photo": ("blur.png", _blurry_photo_bytes(600, 600), "image/png")},
    )
    assert r_blur.status_code == 400
    assert "blurry" in r_blur.json()["detail"].lower()

    # Accept sharp photo -> hits 429 friendly message -> retry succeeds
    r_ok = client.post(
        "/api/jobs",
        data={"idea": "SIP vs RD", "creator_take": "My ₹5,000 SIP check"},
        files={"photo": ("sharp.png", _sharp_photo_bytes(600, 600), "image/png")},
    )
    assert r_ok.status_code == 200
    jid = r_ok.json()["job"]["id"]

    app.state.worker.process_one_job()
    j_fail = client.get("/api/jobs").json()["jobs"][0]
    assert j_fail["status"] == "failed"
    assert "rate/quota limit" in j_fail["error"].lower()

    client.post(f"/api/jobs/{jid}/retry")
    app.state.worker.process_one_job()
    j_done = client.get("/api/jobs").json()["jobs"][0]
    assert j_done["status"] == "done"

    assert client.get(f"/api/jobs/{jid}/video?download=1").content == b"mp4-video-bytes"
    assert client.get(f"/api/jobs/{jid}/metadata").text.strip() == "Title: Test"
    assert client.get(f"/api/jobs/{jid}/script").status_code == 200

    # Settings + disk + delete
    client.post("/api/settings", json={"voice_ref_dir": "my_voice", "music_dir": "my_music"})
    s_json = client.get("/api/settings").json()
    assert s_json["voice_ref_dir"] == "my_voice"
    assert s_json["music_dir"] == "my_music"
    assert s_json["channel_name"] == "@FinReelTelugu"
    assert client.get("/api/disk").json()["job_render_count"] == 1
    assert client.delete(f"/api/jobs/{jid}").json()["deleted"] is True


def test_storyboard_to_sentence_specs_mapping() -> None:
    from src.app.worker import storyboard_to_sentence_specs
    from src.script.schema import Metadata, Scene, Storyboard
    from src.script.variety import pick_variety_style

    beat_seq = ("hook", "problem", "concept", "example", "cta")
    scenes = [
        Scene(
            id=f"s0{i}",
            beat=beat_seq[i - 1],
            english_text=f"English {i}",
            telugu_text=f"తెలుగు {i}",
            voice_text=f"తెలుగు {i}",
            english_caption=f"Cap {i}",
            component="BigNumber",
            component_data={"value": str(i), "label": "L"},
            seconds=None,
        )
        for i in range(1, 6)
    ]
    sb = Storyboard(
        idea="Test idea",
        title="Test",
        hook_options=["Hook 1"],
        beats=[s.beat for s in scenes],
        scenes=scenes,
        calculations=[],
        assumptions=[],
        style=pick_variety_style(1),
        metadata=Metadata(
            title="Test Reel",
            description="Test description. Educational only, not investment advice.",
            hashtags=["#finreel", "#sip", "#rd", "#telugu", "#finance"],
        ),
    )
    specs = storyboard_to_sentence_specs(sb)
    assert len(specs) == 5
    assert specs[0].scene_mode == "photo"
    assert all(sp.scene_mode == "visual" for sp in specs[1:])
    assert specs[0].caption == "English 1"
    assert specs[0].data["value"] == 1

    from src.app.worker import _build_story_split_variants
    v = _build_story_split_variants("He bought a luxury car, gadgets, and threw parties.", "Spent it", "problem")
    themes = [item[1].get("theme") for item in v if item[0] == "StoryVisualCard"]
    assert set(themes) == {"car", "gadgets", "party"}


def test_normalize_card_for_remotion_handles_llm_shapes() -> None:
    from src.app.worker import _normalize_card_for_remotion

    calcs = [{"future_value": 299744, "future_value_formatted": "₹2,99,744"}]
    c1, d1 = _normalize_card_for_remotion("FullScreenCard", {"text": "Save first!"}, "problem", "Fix habits", "English", calcs)
    assert c1 == "TermCard" and d1["meaning"] == "Save first!"

    c2, d2 = _normalize_card_for_remotion("BigNumber", {"value": "₹10"}, "hook", "Daily", "Start small", calcs)
    assert c2 == "BigNumber" and d2["value"] == 10 and d2["prefix"] == "₹"

    c3, d3 = _normalize_card_for_remotion("BarChart", {"labels": ["In", "Out"], "values": [72000, "{{RESULT_0}}"]}, "concept", "Growth", "Compounding", calcs)
    assert c3 == "BarChart" and d3["items"][1]["value"] == 299744.0

    c4, d4 = _normalize_card_for_remotion("Timeline", {"steps": ["Year 1", "Year 20"]}, "example", "Time", "Stay consistent", calcs)
    assert c4 == "Timeline" and d4["steps"][0] == {"marker": "Step 1", "text": "Year 1"}

    c5, d5 = _normalize_card_for_remotion(
        "Comparison",
        {"leftTitle": "Windfall", "leftValue": "₹10L", "rightTitle": "Habit", "rightValue": "Wealth"},
        "example",
        "Habit wins",
        "English",
        calcs,
    )
    assert c5 == "Comparison" and d5["left"]["title"] == "Windfall" and d5["right"]["winner"] is True

    from src.app.safety import format_friendly_error
    remotion_err = RuntimeError("at Gk (http://localhost:3000/bundle.js:35357:429) TypeError")
    assert "rate/quota limit" not in format_friendly_error(remotion_err).lower()


def test_detect_prompt_mode_and_story_generation() -> None:
    import json
    from src.script.generator import detect_prompt_mode, generate_reel_storyboard
    from src.script.llm import LLMAdapter, LLMResponse

    assert detect_prompt_mode("Story Idea: A young man wins ₹10 lakh in a lottery. Moral: save first.") == "story"
    assert detect_prompt_mode("**Story Idea: \"The Salary Trap\"** Two brothers earn ₹40,000, one has EMIs and credit card debt. Moral: freedom.") == "story"
    assert detect_prompt_mode("₹5,000/mo SIP vs Bank RD at 12% vs 6.5% for 10 years") == "math"

    class FakeStoryLLM(LLMAdapter):
        provider_name = "fake"

        def complete_json(self, system_prompt: str, user_prompt: str, temperature: float = 0.4) -> LLMResponse:
            if "storyteller" in system_prompt.lower():
                payload = {
                    "title": "The Tea Seller Lesson",
                    "hook_options": ["He lost ₹10 lakh in one year!"],
                    "beats": ["hook", "problem", "concept", "example", "cta"],
                    "scenes": [
                        {"id": "s1", "beat": "hook", "english_text": "A young man won ten lakh rupees in a lottery and spent it fast.", "english_caption": "Won ten lakh", "component": "BigNumber", "component_data": {"value": 10, "prefix": "₹", "label": "Lakhs Won"}},
                        {"id": "s2", "beat": "problem", "english_text": "He bought a luxury car, expensive gadgets, and threw big parties every week.", "english_caption": "Spent it all", "component": "Checklist", "component_data": {"items": ["Luxury car", "Gadgets", "Parties"]}},
                        {"id": "s3", "beat": "concept", "english_text": "Within one year all his money disappeared and he struggled for basic needs.", "english_caption": "Broke in 1 year", "component": "FullScreenCard", "component_data": {"text": "Spending fast drains wealth."}},
                        {"id": "s4", "beat": "example", "english_text": "A poor tea seller showed him how small daily savings build real wealth.", "english_caption": "Small daily savings", "component": "Timeline", "component_data": {"steps": [{"marker": "Day 1", "text": "Save small"}, {"marker": "Year 5", "text": "Steady wealth"}]}},
                        {"id": "s5", "beat": "cta", "english_text": "Earning money makes you rich, but managing money keeps you wealthy forever.", "english_caption": "Manage your money", "component": "FullScreenCard", "component_data": {"text": "Managing money keeps you wealthy."}},
                    ],
                    "assumptions": [],
                    "metadata": {
                        "title": "The Tea Seller Lesson",
                        "description": "A story on managing money. Educational only, not investment advice.",
                        "hashtags": ["#Story", "#Finance", "#Telugu", "#Wealth", "#FinReel"],
                    },
                }
                return LLMResponse(
                    text=json.dumps(payload),
                    model="fake",
                    prompt_tokens=10,
                    completion_tokens=20,
                    total_tokens=30,
                    wall_seconds=0.1,
                    provider="fake",
                )
            # Telugu Step B
            te_scenes = [
                {"id": f"s{i}", "telugu_text": "తెలుగు కథ", "voice_text": "తెలుగు కథ"}
                for i in range(1, 6)
            ]
            return LLMResponse(
                text=json.dumps({"scenes": te_scenes}),
                model="fake",
                prompt_tokens=10,
                completion_tokens=20,
                total_tokens=30,
                wall_seconds=0.1,
                provider="fake",
            )

    sb, _ = generate_reel_storyboard(
        "Story Idea: A young man wins ₹10 lakh in a lottery and meets a tea seller. Moral: manage money.",
        adapter=FakeStoryLLM(),
        mode="auto",
    )
    assert sb.calculations == []
    assert len(sb.scenes) == 5
    assert "lottery" in sb.scenes[0].english_text.lower()


def test_none_background_and_music_options(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "jobs.db", outputs_root=tmp_path / "outputs" / "jobs", start_worker=False)
    client = TestClient(app)

    home = client.get("/")
    assert home.status_code == 200
    assert "selectBg('none')" in home.text
    assert '<option value="none"' in home.text

    res = client.post(
        "/api/jobs",
        data={
            "idea": "₹5,000/mo SIP vs Bank RD for 10 years",
            "mode": "math",
            "creator_take": "My ₹5,000 comparison",
            "background_choice": "none",
            "music_choice": "none",
        },
        files={"photo": ("creator.png", _sharp_photo_bytes(), "image/png")},
    )
    assert res.status_code == 200
    job = res.json()["job"]
    assert job["background_choice"] == "none"
    assert job["music_choice"] == "none"


def test_ssrf_blocked_and_fd_formula_matches_compounding(tmp_path: Path) -> None:
    import json as _json
    from src.script.finance import fd_rd_future_value

    rec_m = fd_rd_future_value(1000, 7.0, 5, compounding="monthly")
    assert "r / 12" in rec_m.formula
    rec_a = fd_rd_future_value(1000, 7.0, 5, compounding="annual")
    assert "(1 + r)^(1/12) - 1" in rec_a.formula

    app = create_app(db_path=tmp_path / "jobs.db", outputs_root=tmp_path / "outputs" / "jobs", start_worker=False)
    client = TestClient(app)
    res = client.post(
        "/api/jobs",
        data={"idea": "₹5,000/mo SIP vs Bank RD for 10 years", "mode": "math", "creator_take": "My ₹5,000 check"},
        files={"photo": ("creator.png", _sharp_photo_bytes(), "image/png")},
    )
    job = res.json()["job"]
    (Path(job["job_dir"]) / "sync.json").write_text(_json.dumps({"beats": [{"data": {}}]}), encoding="utf-8")

    bad = client.post(
        f"/api/jobs/{job['id']}/beats/0/swap-image",
        json={"url": "http://127.0.0.1:8000/secret.jpg", "slot": 0},
    )
    assert bad.status_code == 400
    assert "private" in bad.json()["detail"].lower()


def test_faceless_job_settings_traversal_and_indian_grouping(tmp_path: Path) -> None:
    import pytest
    from src.script.generator import _select_best_hook
    from src.script.validators import validate_indian_number_format

    with pytest.raises(ValueError):
        validate_indian_number_format("100,00,000")

    picked = _select_best_hook([
        "Do you have 5 things?",
        "Why does ₹5,000 disappear every month?",
    ])
    assert picked == "Why does ₹5,000 disappear every month?"

    app = create_app(db_path=tmp_path / "jobs.db", outputs_root=tmp_path / "outputs" / "jobs", start_worker=False)
    client = TestClient(app)

    faceless = client.post(
        "/api/jobs",
        data={"idea": "₹100 daily habit", "mode": "story", "avatar_pos": "none", "creator_take": "My ₹100 chai test"},
    )
    assert faceless.status_code == 200
    assert faceless.json()["photo_info"]["faceless"] is True

    bad_cfg = client.post(
        "/api/settings",
        json={"voice_ref_dir": "../../Windows", "music_dir": "music"},
    )
    assert bad_cfg.status_code == 400


def test_secret_redaction_openverse_filters_and_token_auth(tmp_path: Path, monkeypatch) -> None:
    import httpx
    import pytest
    from src.app.safety import format_friendly_error, redact_secrets
    from src.script.llm import GeminiAdapter
    from src.vision.online_images import ALLOWED_LICENSES, _has_people_or_logo_metadata

    fake_key = "AIzaSyTestFakeKey1234567890ABCDEF"
    monkeypatch.setenv("GEMINI_API_KEY", fake_key)
    monkeypatch.setenv("FREESOUND_API_KEY", "fs_secret_123456")
    monkeypatch.setenv("PIXABAY_API_KEY", "px_secret_123456")
    monkeypatch.setenv("PEXELS_API_KEY", "pxl_secret_123456")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_123456")
    monkeypatch.setenv("CUSTOM_ACCESS_TOKEN", "tok_secret_123456")
    monkeypatch.setenv("WEBHOOK_SECRET", "wh_secret_123456")
    raw_msg = (
        f"POST https://example.com?key={fake_key} fs_secret_123456 "
        "px_secret_123456 pxl_secret_123456 gsk_secret_123456 tok_secret_123456 wh_secret_123456"
    )
    redacted = redact_secrets(raw_msg)
    for sec in (
        fake_key,
        "fs_secret_123456",
        "px_secret_123456",
        "pxl_secret_123456",
        "gsk_secret_123456",
        "tok_secret_123456",
        "wh_secret_123456",
    ):
        assert sec not in redacted
    assert fake_key not in format_friendly_error(RuntimeError(f"failed with {fake_key}"))

    captured: dict[str, object] = {}

    def _fake_post(self, url, headers=None, json=None):
        captured["url"] = str(url)
        captured["headers"] = dict(headers or {})
        return httpx.Response(400, text=f"bad request key={fake_key}")

    monkeypatch.setattr(httpx.Client, "post", _fake_post)
    adapter = GeminiAdapter(api_key=fake_key, model="gemini-2.5-flash")
    with pytest.raises(RuntimeError) as exc_info:
        adapter.complete_json("sys", "usr")
    assert fake_key not in str(captured["url"])
    assert captured["headers"].get("x-goog-api-key") == fake_key
    assert fake_key not in str(exc_info.value)

    assert "by-sa" not in ALLOWED_LICENSES
    assert _has_people_or_logo_metadata({"title": "Businessman portrait in suit", "tags": []}) is True
    assert _has_people_or_logo_metadata({"title": "Gold coins stacked on desk", "tags": ["finance"]}) is False

    app = create_app(db_path=tmp_path / "jobs.db", outputs_root=tmp_path / "outputs" / "jobs", start_worker=False)
    client = TestClient(app)
    assert client.get("/api/settings").json().get("allow_ai_images") == "false"

    monkeypatch.setenv("FINREEL_ACCESS_TOKEN", "secret-token-123")
    assert client.get("/api/jobs").status_code == 401
    assert client.get("/api/jobs", headers={"Authorization": "Bearer wrong-token"}).status_code == 401
    assert client.get("/api/jobs", headers={"Authorization": "Bearer secret-token-123"}).status_code == 200
    ui_html = client.get("/").text
    assert "initAuthFetch" in ui_html
    assert "finreel_access_token" in ui_html


def test_original_formats_similarity_and_disclosures(tmp_path: Path) -> None:
    from src.script.formats import create_original_format
    from src.script.schema import Metadata, Scene, Storyboard, VarietyStyle
    from src.script.validators import check_formulaic_story, check_storyboard_similarity

    assert create_original_format("SIP", 1).format_id != create_original_format("SIP", 2).format_id

    app = create_app(db_path=tmp_path / "jobs.db", outputs_root=tmp_path / "outputs" / "jobs", start_worker=False)
    client = TestClient(app)
    missing_take = client.post(
        "/api/jobs",
        data={"idea": "SIP vs RD", "avatar_pos": "none", "creator_take": "   "},
    )
    assert missing_take.status_code == 400
    assert "own take" in missing_take.json()["detail"].lower()

    assert check_formulaic_story("A millionaire in faded clothes walked into a bank") != []
    fmt = create_original_format("Test myth", 1)
    sb = Storyboard(
        idea="Test myth",
        title="Myth vs Fact Test",
        format_id=fmt.format_id,
        layout_mode=fmt.layout_mode,
        creator_take="My personal observation",
        sources=["RBI", "SEBI Investor Education"],
        beats=list(fmt.beats),
        scenes=[
            Scene(
                id=f"s{i}",
                beat=b,
                english_text="Why do 80% of savers miss inflation?",
                telugu_text="తెలుగు",
                voice_text="తెలుగు",
                english_caption="Check inflation",
                component="MythFact" if i == 1 else "BigNumber",
            )
            for i, b in enumerate(fmt.beats, start=1)
        ],
        style=VarietyStyle(seed=1, palette_variant="classic-cream", font_pairing="cormorant-dm", motion_style="smooth-glide", photo_motion_direction="zoom-in"),
        metadata=Metadata(title="Test", description="Test summary. Educational only, not investment advice.", hashtags=["#a", "#b", "#c", "#d", "#e"]),
    )
    sim_warnings = check_storyboard_similarity(sb, [sb.model_dump()])
    assert any("repeats the immediately previous video" in w for w in sim_warnings)


def test_azure_engine_derek_multilingual_and_english_voice_specs(tmp_path: Path, monkeypatch) -> None:
    import io
    import httpx
    import numpy as np
    import soundfile as sf
    from src.app.worker import storyboard_to_sentence_specs
    from src.script.schema import Metadata, Scene, Storyboard, VarietyStyle
    from src.voice.engine import AzureEngine

    wav_buf = io.BytesIO()
    sf.write(wav_buf, np.zeros(2400, dtype=np.float32), 24000, format="WAV")
    wav_bytes = wav_buf.getvalue()

    captured: dict[str, object] = {}

    def _fake_post(self, url, headers=None, content=None):
        captured["url"] = str(url)
        captured["headers"] = dict(headers or {})
        captured["body"] = content.decode("utf-8") if isinstance(content, bytes) else str(content)
        return httpx.Response(200, content=wav_bytes)

    monkeypatch.setattr(httpx.Client, "post", _fake_post)
    eng = AzureEngine(api_key="az_test_key_123456", region="eastus", cache_dir=tmp_path / "az_cache")
    dur = eng.synthesize("Save 5,000 rupees every month.", tmp_path / "out.wav")
    assert dur > 0
    assert "eastus.tts.speech.microsoft.com" in str(captured["url"])
    assert captured["headers"].get("Ocp-Apim-Subscription-Key") == "az_test_key_123456"
    assert "en-US-DerekMultilingualNeural" in str(captured["body"])
    assert "<prosody rate='+0%'>" in str(captured["body"])

    fast_eng = AzureEngine(
        api_key="az_test_key_123456", region="eastus", speed=1.2, cache_dir=tmp_path / "az_cache_fast"
    )
    fast_eng.synthesize("Speak faster.", tmp_path / "out_fast.wav")
    assert "<prosody rate='+20%'>" in str(captured["body"])

    sb = Storyboard(
        idea="Test EN",
        title="English Voice Test",
        beats=["hook", "problem", "concept", "example", "cta"],
        scenes=[
            Scene(
                id=f"s{i}",
                beat=b,
                english_text="English spoken sentence.",
                telugu_text="తెలుగు",
                voice_text="తెలుగు",
                english_caption="English voice",
                component="BigNumber",
            )
            for i, b in enumerate(["hook", "problem", "concept", "example", "cta"], start=1)
        ],
        style=VarietyStyle(seed=1, palette_variant="classic-cream", font_pairing="cormorant-dm", motion_style="smooth-glide", photo_motion_direction="zoom-in"),
        metadata=Metadata(title="Test", description="Test summary. Educational only, not investment advice.", hashtags=["#a", "#b", "#c", "#d", "#e"]),
    )
    specs = storyboard_to_sentence_specs(sb)
    assert all(sp.voice_text == "English spoken sentence." for sp in specs)


def test_kokoro_engine_is_local_and_caches_audio(tmp_path: Path, monkeypatch) -> None:
    import numpy as np
    from src.voice.engine import KokoroEngine

    class _Result:
        audio = np.zeros(2400, dtype=np.float32)

    class _Pipeline:
        def __call__(self, text, *, voice, speed, split_pattern):
            assert text == "Save every month."
            assert voice == "am_adam"
            assert speed == 1.1
            assert split_pattern == r"\n+"
            return [_Result()]

    engine = KokoroEngine(cache_dir=tmp_path / "kokoro", speed=1.1)
    monkeypatch.setattr(engine, "_get_pipeline", lambda: _Pipeline())
    assert engine.synthesize("Save every month.", tmp_path / "voice.wav") > 0
    assert engine.MODEL_LICENSE == "Apache-2.0"


def test_kokoro_reads_amounts_and_percentages_as_words():
    from src.voice.engine import normalize_finance_narration

    spoken = normalize_finance_narration('₹1,000 at 10% becomes ₹1,100, then ₹1,210.')
    assert spoken == 'one thousand rupees at ten percent becomes one thousand one hundred rupees, then one thousand two hundred and ten rupees.'
    assert normalize_finance_narration('₹50.50 at 6.5%.') == 'fifty point five rupees at six point five percent.'
    assert normalize_finance_narration('Keep ₹500, then review.') == 'Keep five hundred rupees, then review.'


