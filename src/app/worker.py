"""Single-worker sequential job runner with stage caching and resume support."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

from src.app.db import STAGES, JobDatabase
from src.app.safety import KeepAwakeGuard, format_friendly_error

StageRunner = Callable[[str, dict[str, Any], dict[str, str]], dict[str, str] | None]


def _visual_sentence_id(sentence_id: str) -> str:
    """Remove only the sync splitter's single-letter suffix."""
    return re.sub(r'_[a-z]$', '', sentence_id, flags=re.IGNORECASE)


def _stage_artifact_exists(stage: str, job_dir: Path) -> bool:
    """Verify whether the cached artifact for a completed stage exists on disk."""
    if stage == "script":
        return (job_dir / "script.json").is_file()
    if stage == "voice":
        return (job_dir / "voice_mix.wav").is_file() and (job_dir / "sync.json").is_file()
    if stage == "cutout":
        return (job_dir / "cutout.png").is_file() and (job_dir / "cutout_meta.json").is_file()
    if stage == "render":
        return (job_dir / "video.mp4").is_file() and (job_dir / "metadata.txt").is_file()
    return False


def _word_trim(text: str, max_chars: int = 48) -> str:
    """Trim text to <= max_chars at a word boundary without cutting mid-word."""
    t = " ".join(text.split())
    if len(t) <= max_chars:
        return t
    cut = t[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut or t[:max_chars]


def _resolve_placeholders(val: Any, calc_results: list[dict[str, Any]]) -> Any:
    """Resolve {{RESULT_i}} placeholders in strings/lists/dicts using storyboard calculations."""
    import re

    if isinstance(val, str):
        m = re.fullmatch(r"\{\{RESULT_(\d+)\}\}", val.strip())
        if m:
            idx = int(m.group(1))
            if idx < len(calc_results):
                return calc_results[idx].get("future_value") or calc_results[idx].get("total") or 0
        for idx, rec in enumerate(calc_results):
            fmt = str(rec.get("future_value_formatted") or rec.get("future_value") or "")
            val = val.replace(f"{{{{RESULT_{idx}}}}}", fmt)
        return val
    if isinstance(val, list):
        return [_resolve_placeholders(x, calc_results) for x in val]
    if isinstance(val, dict):
        return {k: _resolve_placeholders(v, calc_results) for k, v in val.items()}
    return val


def _normalize_card_for_remotion(
    component: str,
    raw_data: dict[str, Any],
    beat: str,
    caption: str,
    english_text: str,
    calc_results: list[dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    """Map LLM component_data into exact Remotion card component props."""
    import re

    data = _resolve_placeholders(dict(raw_data or {}), calc_results)
    if component == "FullScreenCard" or (component == "TermCard" and "meaning" not in data):
        text = str(data.get("text") or english_text or caption)
        return "TermCard", {
            "term": beat.upper(),
            "expansion": caption,
            "meaning": text,
        }

    if component == "BigNumber":
        raw_val = data.get("value", 0)
        prefix = str(data.get("prefix", ""))
        if isinstance(raw_val, str):
            if "₹" in raw_val and not prefix:
                prefix = "₹"
            nums = re.findall(r"[\d.]+", raw_val.replace(",", ""))
            num_val = float(nums[0]) if nums else 0
            num_val = int(num_val) if float(num_val).is_integer() else num_val
        else:
            num_val = raw_val
        return "BigNumber", {
            "value": num_val,
            "prefix": prefix,
            "suffix": str(data.get("suffix", "")),
            "label": str(data.get("label") or caption),
            "sublabel": " ".join(str(data.get("sublabel") or english_text).split()[:6]),
        }

    if component == "BarChart" and "items" not in data:
        labels = list(data.get("labels") or ["Invested", "Value"])
        values = list(data.get("values") or [100, 300])
        items = []
        for idx, (lbl, val) in enumerate(zip(labels, values)):
            try:
                num = float(val)
            except (TypeError, ValueError):
                num = 0.0
            disp = f"₹{int(round(num)):,}" if num >= 100 else str(val)
            items.append(
                {
                    "label": str(lbl),
                    "value": num,
                    "displayValue": disp,
                    "highlight": idx == len(labels) - 1,
                }
            )
        return "BarChart", {"items": items, "caption": caption}

    if component == "Timeline":
        steps_in = list(data.get("steps") or [])
        norm_steps = []
        for idx, st in enumerate(steps_in):
            if isinstance(st, dict) and "marker" in st and "text" in st:
                norm_steps.append(st)
            else:
                norm_steps.append({"marker": f"Step {idx + 1}", "text": str(st)})
        if not norm_steps:
            norm_steps = [{"marker": beat.upper(), "text": english_text or caption}]
        return "Timeline", {"steps": norm_steps}

    if component == "Comparison" and ("left" not in data or "right" not in data):
        return "Comparison", {
            "left": {
                "title": str(data.get("leftTitle") or "Before"),
                "metric": str(data.get("leftValue") or "—"),
                "note": str(data.get("leftNote") or ""),
                "winner": False,
            },
            "right": {
                "title": str(data.get("rightTitle") or "After"),
                "metric": str(data.get("rightValue") or caption),
                "note": str(data.get("rightNote") or ""),
                "winner": True,
            },
        }

    if component == "Checklist":
        items = [str(x) for x in (data.get("items") or []) if str(x).strip()]
        if not items:
            items = [caption, english_text[:60] or caption]
        return "Checklist", {"items": items}

    if component == "LineChart":
        pts_in = list(data.get("points") or [])
        norm_pts = []
        for idx, pt in enumerate(pts_in):
            if isinstance(pt, dict):
                val = pt.get("value", 0)
                try:
                    num = float(val)
                except (TypeError, ValueError):
                    num = 0.0
                norm_pts.append(
                    {
                        "year": str(pt.get("year") or pt.get("label") or f"Step {idx + 1}"),
                        "value": num,
                        "display": str(pt.get("display") or pt.get("displayValue") or num),
                    }
                )
        if not norm_pts:
            norm_pts = [
                {"year": "Start", "value": 10, "display": "1x"},
                {"year": "End", "value": 30, "display": "3x"},
            ]
        return "LineChart", {"points": norm_pts, "caption": str(data.get("caption") or caption)}

    if component == "MythFact":
        return "MythFact", {
            "myth": str(data.get("myth") or caption),
            "fact": str(data.get("fact") or english_text[:100] or caption),
        }

    if component == "CalculatorPanel":
        inputs = list(data.get("inputs") or [{"label": "Input", "value": caption}])
        try:
            res_val = float(data.get("resultValue", 0))
            res_val = int(res_val) if res_val.is_integer() else res_val
        except (TypeError, ValueError):
            res_val = 0
        return "CalculatorPanel", {
            "inputs": inputs[:3],
            "resultLabel": str(data.get("resultLabel") or "Result"),
            "resultValue": res_val,
            "resultPrefix": str(data.get("resultPrefix", "₹")),
            "assumption": str(data.get("assumption") or caption),
        }

    if component == "FlowDiagram":
        nodes = list(data.get("nodes") or [])
        if not nodes:
            nodes = [
                {"label": beat.upper(), "sub": caption},
                {"label": "Result", "sub": english_text[:36] or caption, "highlight": True},
            ]
        return "FlowDiagram", {"nodes": nodes[:4]}

    if component == "StepList":
        raw_steps = list(data.get("steps") or [])
        norm_steps = []
        for idx, st in enumerate(raw_steps[:4]):
            if isinstance(st, dict):
                raw_t = str(st.get("title") or st.get("text") or caption)
                norm_steps.append(
                    {
                        "num": str(st.get("num") or idx + 1),
                        "title": " ".join(raw_t.split()[:6]),
                        "detail": str(st.get("detail") or ""),
                    }
                )
            elif str(st).strip():
                norm_steps.append({"num": str(idx + 1), "title": " ".join(str(st).strip().split()[:6])})
        if not norm_steps:
            norm_steps = [{"num": "1", "title": caption}]
        return "StepList", {"steps": norm_steps}

    return component, data


def _build_story_split_variants(
    english_text: str,
    caption: str,
    beat: str,
    used_themes: set[str] | None = None,
) -> list[tuple[str, dict[str, Any], str]]:
    """Analyze story narration for concrete objects and return non-repeating visual cards."""
    from src.vision.product_images import extract_unique_story_visuals

    return extract_unique_story_visuals(english_text, caption, beat, used_themes=used_themes)


def _split_sentences(text: str) -> list[str]:
    """Split narration into clean spoken sentences at ., !, ?, । boundaries."""
    import re

    parts = [p.strip() for p in re.split(r"(?<=[.!?।])\s+", text.strip()) if p.strip()]
    return parts or [text.strip()]


def _short_sub_caption(en_part: str, fallback: str) -> str:
    """Extract a crisp 3-6 word caption from a spoken English sub-sentence."""
    words = [w for w in en_part.strip().split() if w]
    if not words:
        return fallback
    if len(words) <= 6:
        return " ".join(words).rstrip(".,!?;:")
    return " ".join(words[:5]).rstrip(".,!?;:") + "…"


def storyboard_to_sentence_specs(sb: Any, prior_visual_queries: set[str] | None = None) -> list[Any]:
    """Convert a Storyboard into sentence specs with exact English subtitles."""
    from src.pipeline.sync import SentenceSpec
    from src.vision.product_images import build_motion_card_for_sentence, build_script_matched_visuals

    calc_results = [
        (c.result if hasattr(c, "result") else {}) for c in getattr(sb, "calculations", [])
    ]
    total_est = sum(float(s.seconds or 6.0) for s in sb.scenes)
    speed = 1.08 if total_est > 45.0 else 1.0

    used_themes: set[str] = set(prior_visual_queries or ())
    specs: list[SentenceSpec] = []
    for i, s in enumerate(sb.scenes):
        comp, data = _normalize_card_for_remotion(
            s.component,
            dict(s.component_data),
            s.beat,
            s.english_caption,
            s.english_text,
            calc_results,
        )
        variants = build_script_matched_visuals(s.english_text, s.english_caption, s.beat, used_queries=used_themes)
        en_sents = _split_sentences(s.english_text)
        spoken_sents = en_sents

        # Align spoken sentences 1-to-1 with visual cards when multiple sentences exist
        if len(spoken_sents) >= 2 and len(en_sents) >= 2:
            n_pairs = min(len(spoken_sents), len(en_sents))
            if len(spoken_sents) > n_pairs:
                spoken_sents = spoken_sents[: n_pairs - 1] + [" ".join(spoken_sents[n_pairs - 1 :])]
            if len(en_sents) > n_pairs:
                en_sents = en_sents[: n_pairs - 1] + [" ".join(en_sents[n_pairs - 1 :])]
            for p_idx, (spoken_part, en_part) in enumerate(zip(spoken_sents, en_sents)):
                is_first_overall = i == 0 and p_idx == 0
                sub_cap = _short_sub_caption(en_part, s.english_caption)
                if p_idx == 0:
                    p_comp, p_data, p_cap = comp, data, sub_cap
                elif p_idx == 1:
                    sub_vars = build_script_matched_visuals(en_part, sub_cap, s.beat, used_queries=used_themes)
                    if sub_vars:
                        p_comp, p_data, p_cap = sub_vars[0]
                    else:
                        p_comp, p_data = build_motion_card_for_sentence(en_part, sub_cap, s.beat, variant_idx=p_idx)
                        p_cap = sub_cap
                else:
                    p_comp, p_data = build_motion_card_for_sentence(en_part, sub_cap, s.beat, variant_idx=p_idx)
                    p_cap = sub_cap
                specs.append(
                    SentenceSpec(
                        sentence_id=f"{s.id}_{p_idx + 1}",
                        beat=s.beat,
                        voice_text=spoken_part,
                        caption=spoken_part,
                        header=s.english_caption,
                        tag=s.beat.upper(),
                        component=p_comp,
                        data=p_data,
                        photo_mode="full_zoom" if is_first_overall else "cutout",
                        scene_mode="photo" if is_first_overall else "visual",
                        speed=speed,
                        split_component=variants[0][0],
                        split_data=variants[0][1],
                        split_caption=variants[0][2],
                        split_variants=variants,
                    )
                )
        else:
            split_comp, split_data, split_cap = variants[0]
            specs.append(
                SentenceSpec(
                    sentence_id=s.id,
                    beat=s.beat,
                    voice_text=s.english_text,
                    caption=s.english_text,
                    header=s.english_caption,
                    tag=s.beat.upper(),
                    component=comp,
                    data=data,
                    photo_mode="full_zoom" if i == 0 else "cutout",
                    scene_mode="photo" if i == 0 else "visual",
                    speed=speed,
                    split_component=split_comp,
                    split_data=split_data,
                    split_caption=split_cap,
                    split_variants=variants,
                )
            )
    return specs


def _master_mp4_audio(mp4_path: Path) -> None:
    """Two-pass loudnorm on the exported MP4 audio stream (-14.0 LUFS, TP <= -1.6 dBFS)."""
    r1 = subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp4_path), "-af", "loudnorm=I=-14.0:TP=-1.6:LRA=7.0:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    js, je = r1.stderr.rfind("{"), r1.stderr.rfind("}") + 1
    m = json.loads(r1.stderr[js:je]) if (js != -1 and je > js) else {}
    af2 = (
        f"loudnorm=I=-14.0:TP=-1.6:LRA=7.0:measured_I={m['input_i']}:measured_LRA={m['input_lra']}"
        f":measured_TP={m['input_tp']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true"
        if m else "loudnorm=I=-14.0:TP=-1.6:LRA=7.0"
    )
    tmp_mp4 = mp4_path.with_suffix(".master.mp4")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(mp4_path), "-c:v", "copy", "-af", af2, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp_mp4)],
        check=True, capture_output=True,
    )
    tmp_mp4.replace(mp4_path)


def default_stage_runner(stage: str, job: dict[str, Any], settings: dict[str, str]) -> dict[str, str] | None:
    """Execute one real FinReel pipeline stage, caching outputs in job_dir."""
    job_dir = Path(job["job_dir"])
    job_dir.mkdir(parents=True, exist_ok=True)
    repo_root = Path(__file__).resolve().parents[2]

    if stage == "script":
        from src.script.generator import generate_reel_storyboard
        from src.script.llm import GeminiAdapter, GroqAdapter
        from src.script.validators import check_formulaic_story, check_storyboard_similarity

        if os.environ.get("GEMINI_API_KEY", "").strip():
            adapter = GeminiAdapter()
        elif os.environ.get("GROQ_API_KEY", "").strip():
            adapter = GroqAdapter()
        else:
            from src.script.local_script import build_local_storyboard

            src_list = [s.strip() for s in str(job.get("sources") or "").split(",") if s.strip()]
            sb = build_local_storyboard(job["idea"], creator_take=job.get("creator_take") or "", sources=src_list)
            (job_dir / "script.json").write_text(sb.model_dump_json(indent=2), encoding="utf-8")
            return None

        recent_sbs: list[dict[str, Any]] = []
        jobs_root = job_dir.parent
        if jobs_root.is_dir():
            prev_dirs = sorted(
                (d for d in jobs_root.iterdir() if d.is_dir() and d.name != job["id"] and (d / "script.json").is_file()),
                key=lambda d: d.stat().st_mtime,
                reverse=True,
            )
            for pd in prev_dirs[:10]:
                try:
                    recent_sbs.append(json.loads((pd / "script.json").read_text(encoding="utf-8")))
                except Exception:
                    continue
        last_fmt = str(recent_sbs[0].get("format_id") or "") if recent_sbs else None
        req_fmt = (job.get("format_id") or "auto").strip()

        note_file = job_dir / "stage_note.txt"
        note_file.write_text("Writing the English script...", encoding="utf-8")
        src_list = [s.strip() for s in str(job.get("sources") or "").split(",") if s.strip()] or None
        sb, _ = generate_reel_storyboard(
            job["idea"],
            adapter=adapter,
            mode=job.get("mode", "auto"),
            seed=int.from_bytes(job["id"].encode("utf-8"), "little"),
            format_id=None if req_fmt == "auto" else req_fmt,
            last_format=last_fmt,
            creator_take=job.get("creator_take") or "",
            sources=src_list,
        )
        sim_warnings = check_storyboard_similarity(sb, recent_sbs) + check_formulaic_story(job["idea"])
        if sim_warnings:
            note_file.write_text(" | ".join(sim_warnings[:2]), encoding="utf-8")
            raise ValueError(
                "Originality gate blocked this reel: " + " | ".join(sim_warnings[:2])
            )
        else:
            note_file.unlink(missing_ok=True)
        (job_dir / "script.json").write_text(sb.model_dump_json(indent=2), encoding="utf-8")
        return None

    if stage == "voice":
        from src.pipeline.motion_qa import pick_non_repeating_seed, plan_transitions
        from src.pipeline.sync import synthesize_synced_reel
        from src.pipeline.youtube_qa import validate_render_specs
        from src.script.schema import Storyboard
        from src.voice.audio_library import load_licensed_library, select_music_track
        from src.voice.audio_qa import measure_audio_qa
        from src.voice.engine import KokoroEngine
        from src.voice.music_sync import detect_beat_grid, mix_voice_music_sfx
        from src.voice.sfx import render_sfx_track

        sb = Storyboard.model_validate_json((job_dir / "script.json").read_text(encoding="utf-8"))
        prior_visual_queries: set[str] = set()
        for prev_sync in sorted(job_dir.parent.glob("*/sync.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            if prev_sync.parent == job_dir:
                continue
            try:
                prev_data = json.loads(prev_sync.read_text(encoding="utf-8"))
                for prev_beat in prev_data.get("beats", []):
                    prev_visual = prev_beat.get("data") or {}
                    for query in [prev_visual.get("imageQuery"), *(prev_visual.get("imageQueries") or [])]:
                        if isinstance(query, str) and query.strip():
                            prior_visual_queries.add(query.strip())
            except (OSError, json.JSONDecodeError):
                continue
            if len(prior_visual_queries) >= 30:
                break
        specs = storyboard_to_sentence_specs(sb, prior_visual_queries=prior_visual_queries)
        validate_render_specs(specs)
        user_speed = float(job.get("voice_speed") or 1.0)
        if abs(user_speed - 1.0) > 0.01:
            for sp in specs:
                sp.speed = round(max(0.85, min(1.3, user_speed)), 2)

        music_dir = settings.get("music_dir", "music")
        tracks, _ = load_licensed_library(music_dir)
        tracks = [t for t in tracks if "youtube" in t.platforms_allowed]
        music_choice = (job.get("music_choice") or "auto").strip()
        selected_music = None
        if music_choice.lower() == "none":
            selected_music = None
        elif music_choice and music_choice != "auto":
            selected_music = next(
                (t for t in tracks if t.audio_path.name == music_choice or t.title == music_choice),
                None,
            )
            if selected_music is None:
                raise ValueError("Selected music needs complete license metadata listing YouTube. Choose None or a documented track.")
        if selected_music is None and music_choice.lower() != "none":
            selected_music = next(
                (t for t in tracks if "691837" in t.source_url or t.title == "Easy Going Music Loop"),
                None,
            ) or select_music_track(tracks, preferred_bpm=(90.0, 100.0), mood="calm")
        beat_grid = (
            detect_beat_grid(selected_music.audio_path, bpm_hint=selected_music.bpm)
            if selected_music is not None
            else None
        )

        engine = KokoroEngine(voice=KokoroEngine.DEFAULT_VOICE, pause_seconds=0.16, max_sentences_per_chunk=2)
        stem_wav = job_dir / "voice_stem.wav"
        sync_res = synthesize_synced_reel(
            specs,
            engine,
            stem_wav,
            fps=30,
            pause_seconds=0.16,
            voice_polish_v2=True,
            beat_grid=beat_grid,
            single_photo_hook_only=True,
        )
        if sync_res.total_seconds > 60.0:
            boost = round(min(1.25, (specs[0].speed if specs else 1.0) * (sync_res.total_seconds / 58.0)), 2)
            for sp in specs:
                sp.speed = boost
            sync_res = synthesize_synced_reel(
                specs,
                engine,
                stem_wav,
                fps=30,
                pause_seconds=0.12,
                voice_polish_v2=True,
                beat_grid=beat_grid,
                single_photo_hook_only=True,
            )
        if (job.get("avatar_pos") or "top-left") == "none":
            for beat in sync_res.beats:
                beat.scene_mode = "visual"
            sync_res.photo_total_seconds = 0.0
            sync_res.photo_fraction = 0.0
        voice_qa = measure_audio_qa(stem_wav)

        _, motion_seed = pick_non_repeating_seed(repo_root / "caches" / "seed_history.json")
        transitions = plan_transitions(sync_res.beats, seed=motion_seed, max_types=4)
        tr_by_to = {t.to_id: t for t in transitions}

        sfx_wav = job_dir / "sfx.wav"
        sfx_events: list[tuple[float, str]] = [(0.15, "riser")]
        for i, b in enumerate(sync_res.beats):
            if i == 0:
                continue
            if job.get("visual_style") == "animated" and _visual_sentence_id(b.sentence_id) == _visual_sentence_id(sync_res.beats[i - 1].sentence_id):
                continue
            tr = tr_by_to.get(b.sentence_id)
            mid_t = (tr.time_s + tr.duration_s * 0.5) if tr else b.start_sec
            t_type = tr.transition_type if tr else "slide-up"
            kind = "whoosh" if t_type in ("zoom-through", "push", "iris") else ("swipe" if t_type in ("wipe", "flip") else "pop")
            sfx_events.append((mid_t, kind))
        render_sfx_track(
            sync_res.total_seconds,
            sfx_events,
            voice_peak_dbfs=voice_qa.true_peak_dbfs,
            out_wav_path=sfx_wav,
        )
        mix_wav = job_dir / "voice_mix.wav"
        mix_voice_music_sfx(
            stem_wav,
            mix_wav,
            sfx_wav=sfx_wav,
            music_wav=selected_music.audio_path if selected_music else None,
        )
        sync_payload = {
            "total_frames": sync_res.total_frames,
            "total_seconds": sync_res.total_seconds,
            "motion_seed": motion_seed,
            "music_title": selected_music.title if selected_music else "",
            "music_url": selected_music.source_url if selected_music else "",
            "music_license": selected_music.license_name if selected_music else "",
            "music_attribution": selected_music.attribution_text if selected_music and selected_music.attribution_required else "",
            "beats": [
                {
                    "sentenceId": b.sentence_id,
                    "beat": b.beat,
                    "startFrame": b.start_frame,
                    "endFrame": b.end_frame,
                    "caption": b.caption,
                    "header": b.header,
                    "tag": b.tag,
                    "component": b.component,
                    "data": b.data,
                    "photoMode": b.photo_mode,
                    "sceneMode": b.scene_mode,
                    "wordTimings": b.word_timings,
                    "disclaimer": settings.get("disclaimer_text") or "Educational only, not investment advice",
                    "transitionIn": tr_by_to[b.sentence_id].transition_type if b.sentence_id in tr_by_to else None,
                }
                for b in sync_res.beats
            ],
        }
        (job_dir / "sync.json").write_text(json.dumps(sync_payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return None

    if stage == "cutout":
        from PIL import Image, ImageFilter
        from src.pipeline.motion_qa import detect_cutout_face_box
        from src.vision.bg_library import load_background_library, select_background_from_library
        from src.vision.cutout import create_cutout

        cutout_out = job_dir / "cutout.png"
        photo_p = Path(job.get("photo_path") or "")
        if (job.get("avatar_pos") or "top-left") == "none" and not photo_p.is_file():
            Image.new("RGBA", (16, 16), (0, 0, 0, 0)).save(cutout_out)
            face_box = None
        else:
            create_cutout(job["photo_path"], cutout_out)
            with Image.open(cutout_out) as cim:
                bbox = cim.getbbox()
                if bbox and bbox[3] < cim.height:
                    cim = cim.crop((0, 0, cim.width, bbox[3]))
                    cim.save(cutout_out)
                if cim.width < 1080:
                    scale = 1280.0 / max(1, cim.width)
                    new_size = (1280, int(round(cim.height * scale)))
                    up = cim.resize(new_size, Image.Resampling.LANCZOS).filter(
                        ImageFilter.UnsharpMask(radius=1.0, percent=70, threshold=3)
                    )
                    up.save(cutout_out)
            face_box = detect_cutout_face_box(cutout_out)
        meta: dict[str, Any] = {"face_box": face_box, "bg_attribution": ""}
        if job.get("visual_style") == "animated":
            meta["bg_attribution"] = "Original illustrated scenes"
            (job_dir / "cutout_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            return None
        bg_choice = (job.get("background_choice") or "auto").strip()
        custom_bg = next(iter(list(job_dir.glob("bg_custom.*"))), None)
        if bg_choice.lower() == "none":
            meta["bg_attribution"] = "None (clean gradient)"
        elif bg_choice == "custom" and custom_bg is not None and custom_bg.is_file():
            shutil.copy2(custom_bg, job_dir / "bg_photo.jpg")
            meta["bg_attribution"] = "Custom uploaded background"
        elif bg_choice != "auto":
            picked = (repo_root / "assets" / "backgrounds" / Path(bg_choice).name).resolve()
            if picked.is_file():
                shutil.copy2(picked, job_dir / "bg_photo.jpg")
                meta["bg_attribution"] = f"Selected local background: {picked.name}"
        else:
            from src.vision.online_images import build_image_query_from_sentence, fetch_online_scene_image

            bg_q = build_image_query_from_sentence(job["idea"], "")
            online_bg = fetch_online_scene_image(
                bg_q, f"bg_{job['id']}", cache_dir=repo_root / "caches" / "online_images"
            )
            if online_bg is not None and online_bg[0].is_file():
                shutil.copy2(online_bg[0], job_dir / "bg_photo.jpg")
                lic_m = json.loads(online_bg[1].read_text(encoding="utf-8"))
                meta["bg_attribution"] = str(lic_m.get("attribution") or f"Openverse ({bg_q})")
            else:
                lib_entries = load_background_library(repo_root / "assets" / "backgrounds")
                if lib_entries:
                    winner, _, _ = select_background_from_library(
                        job["idea"],
                        library_dir=repo_root / "assets" / "backgrounds",
                        qa_dir=job_dir / "qa_backgrounds",
                    )
                    shutil.copy2(winner.entry.image_path, job_dir / "bg_photo.jpg")
                    meta["bg_attribution"] = f"Image by {winner.entry.photographer} on Pixabay ({winner.entry.page_url})"
        (job_dir / "cutout_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

        # Source script-matched scene images: optional Gemini AI (when allow_ai_images=true),
        # safe Openverse (CC0/PDM/CC-BY, face/logo-filtered), then non-repeating local library
        sync_path = job_dir / "sync.json"
        if sync_path.is_file():
            from src.vision.online_images import build_image_queries_for_sentence, fetch_online_image_batch
            from src.vision.product_images import find_library_photo_for_theme, generate_product_image

            allow_ai_images = str(settings.get("allow_ai_images", "false")).strip().lower() in ("true", "1", "yes")
            sync_data = json.loads(sync_path.read_text(encoding="utf-8"))
            updated_sync = False
            online_credits: list[str] = []
            used_online_urls: set[str] = set()
            used_local_paths: set[Path] = set()
            ai_cache_dir = repo_root / "caches" / "product_images"
            online_cache_dir = repo_root / "caches" / "online_images"
            for b in sync_data.get("beats", []):
                if b.get("component") == "StoryVisualCard":
                    bdata = b.get("data") or {}
                    slug = str(bdata.get("imageSlug") or bdata.get("theme") or "scene")
                    headline = str(bdata.get("headline") or b.get("caption") or "Finance Story")
                    detail = str(bdata.get("detail") or headline)
                    fetched_paths: list[Path] = []
                    if allow_ai_images:
                        prompt = str(
                            bdata.get("imagePrompt")
                            or f"Clean editorial 2D/3D illustration for an Indian personal finance story: {headline}. {detail[:120]}. Minimal, modern, high-contrast, no text."
                        )
                        ai_img = generate_product_image(prompt, slug, cache_dir=ai_cache_dir)
                        if ai_img is not None and ai_img.is_file():
                            fetched_paths.append(ai_img)
                            online_credits.append(f"AI Illustration ({headline})")
                    if not fetched_paths:
                        queries = list(bdata.get("imageQueries") or [])
                        if not queries:
                            primary_q = bdata.get("imageQuery")
                            queries = (
                                [str(primary_q)]
                                if primary_q
                                else build_image_queries_for_sentence(detail, headline, count=3)
                            )
                        for q_idx, q in enumerate(queries[:2]):
                            batch = fetch_online_image_batch(
                                str(q),
                                f"{slug}_q{q_idx}",
                                count=1,
                                cache_dir=online_cache_dir,
                                exclude_urls=used_online_urls,
                            )
                            for gen_p, lic_p in batch:
                                if gen_p.is_file():
                                    fetched_paths.append(gen_p)
                                if lic_p.is_file():
                                    lic_meta = json.loads(lic_p.read_text(encoding="utf-8"))
                                    if lic_meta.get("page_url"):
                                        used_online_urls.add(str(lic_meta["page_url"]))
                                    if lic_meta.get("attribution"):
                                        online_credits.append(str(lic_meta["attribution"]))
                            if fetched_paths:
                                break
                    if not fetched_paths:
                        fallback_p = find_library_photo_for_theme(
                            str(bdata.get("theme", "savings")),
                            headline,
                            library_dir=repo_root / "assets" / "backgrounds",
                            detail=detail,
                            exclude_paths=used_local_paths,
                        )
                        if fallback_p is not None and fallback_p.is_file():
                            fetched_paths.append(fallback_p)
                            used_local_paths.add(fallback_p.resolve())
                    if fetched_paths:
                        copied_srcs: list[str] = []
                        for f_idx, src_p in enumerate(fetched_paths[:4]):
                            local_name = f"prod_{slug}_{f_idx}{src_p.suffix}"
                            shutil.copy2(src_p, job_dir / local_name)
                            copied_srcs.append(f"job_{job['id']}_{local_name}")
                        bdata["imageSrc"] = copied_srcs[0]
                        if len(copied_srcs) > 1:
                            bdata["extraImages"] = copied_srcs[1:]
                        updated_sync = True
            if online_credits:
                meta["online_credits"] = sorted(set(online_credits))
                (job_dir / "cutout_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            if updated_sync:
                sync_path.write_text(json.dumps(sync_data, indent=2, ensure_ascii=False), encoding="utf-8")
        return None

    if stage == "render":
        from src.script.schema import Storyboard
        from src.script.validators import _collect_allowed_numbers_from_calcs, validate_beat_visual_numbers

        sb = Storyboard.model_validate_json((job_dir / "script.json").read_text(encoding="utf-8"))
        sync_data = json.loads((job_dir / "sync.json").read_text(encoding="utf-8"))
        cut_meta = json.loads((job_dir / "cutout_meta.json").read_text(encoding="utf-8"))
        calc_results = [c.result for c in getattr(sb, "calculations", [])]
        allowed_nums = _collect_allowed_numbers_from_calcs(sb.calculations) if sb.calculations else None
        scene_by_id = {s.id: s for s in sb.scenes}
        for b in sync_data.get("beats", []):
            norm_comp, norm_data = _normalize_card_for_remotion(
                b["component"], b.get("data", {}), b.get("beat", "point"), b.get("caption", ""), b.get("header", ""), calc_results
            )
            if allowed_nums is not None and norm_comp not in ("StoryVisualCard", "TermCard"):
                base_sid = str(b.get("sentenceId") or "").split("_")[0]
                src_scene = scene_by_id.get(base_sid)
                spoken_ctx = f"{b.get('caption', '')} {b.get('header', '')} {src_scene.english_text if src_scene else ''}"
                try:
                    validate_beat_visual_numbers(spoken_ctx, norm_data, allowed_nums)
                except ValueError:
                    norm_comp = "TermCard"
                    norm_data = {"term": b.get("tag", "INFO"), "expansion": b.get("header", ""), "meaning": b.get("caption", "")}
            b["component"] = norm_comp
            b["data"] = norm_data

        pub_dir = repo_root / "video" / "public"
        cutout_pub = f"job_{job['id']}_cutout.png"
        audio_pub = f"job_{job['id']}_audio.wav"
        bg_pub = f"job_{job['id']}_bg.jpg"
        props_file = repo_root / "video" / "out" / f"{job['id']}_props.json"
        props_file.parent.mkdir(parents=True, exist_ok=True)

        shutil.copy2(job_dir / "cutout.png", pub_dir / cutout_pub)
        shutil.copy2(job_dir / "voice_mix.wav", pub_dir / audio_pub)

        av_pos = job.get("avatar_pos") or "top-left"
        props: dict[str, Any] = {
            "cutoutSrc": cutout_pub,
            "audioSrc": audio_pub,
            "seed": sync_data.get("motion_seed", 1),
            "durationInFrames": sync_data["total_frames"],
            "captionLanguage": job.get("caption_language") or "en",
            "captionStyle": job.get("caption_style") or "bold-stroke",
            "headlineLanguage": job.get("headline_language") or "en",
            "aspectRatio": job.get("aspect_ratio") or "9:16",
            "cardScale": float(job.get("card_scale") or 1.0),
            "showCornerAvatar": av_pos != "none",
            "cornerAvatarPosition": "top-right" if av_pos == "top-right" else "top-left",
            "channelName": settings.get("channel_name") or "@FinReelTelugu",
            "disclaimerText": settings.get("disclaimer_text") or "Educational purposes only • Not investment advice",
            "layoutMode": getattr(sb, "layout_mode", "classic-card"),
            "visualStyle": job.get("visual_style") or "classic",
            "sources": getattr(sb, "sources", []),
            "cutoutFaceBox": cut_meta["face_box"],
            "beats": sync_data["beats"],
        }
        if sync_data.get("subtitleCues"):
            props["subtitleCues"] = sync_data["subtitleCues"]
        has_bg = (job_dir / "bg_photo.jpg").is_file()
        if has_bg:
            shutil.copy2(job_dir / "bg_photo.jpg", pub_dir / bg_pub)
            props["photoBackgroundSrc"] = bg_pub

        copied_prods: list[Path] = []
        for prod_f in list(job_dir.glob("prod_*.png")) + list(job_dir.glob("prod_*.jpg")):
            dest_p = pub_dir / f"job_{job['id']}_{prod_f.name}"
            shutil.copy2(prod_f, dest_p)
            copied_prods.append(dest_p)

        props_file.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")

        vid_out = job_dir / "video.mp4"
        prog_file = job_dir / "render_progress.txt"
        prog_file.write_text("0", encoding="utf-8")
        npx_cmd = "npx.cmd" if os.name == "nt" else "npx"
        try:
            import re as _re

            cmd = [
                npx_cmd,
                "remotion",
                "render",
                "src/index.ts",
                "SyncedReel",
                str(vid_out.resolve()),
                f"--props={props_file.resolve()}",
                "--audio-bitrate=192k",
                "--concurrency=3",
                "--overwrite",
            ]
            proc = subprocess.Popen(
                cmd,
                cwd=str(repo_root / "video"),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            tail_lines: list[str] = []
            if proc.stdout is not None:
                for line in proc.stdout:
                    tail_lines.append(line.rstrip())
                    if len(tail_lines) > 25:
                        tail_lines.pop(0)
                    m = _re.search(r"Rendered\s+(\d+)/(\d+)", line)
                    if m and int(m.group(2)) > 0:
                        pct = min(99, int(round(int(m.group(1)) * 100 / int(m.group(2)))))
                        prog_file.write_text(str(pct), encoding="utf-8")
            rc = proc.wait()
            if rc != 0:
                tail = "\n".join(tail_lines)[-600:]
                raise RuntimeError(f"Remotion render failed (exit {rc}): {tail}")
            prog_file.write_text("100", encoding="utf-8")
            _master_mp4_audio(vid_out)
        finally:
            for p in (pub_dir / cutout_pub, pub_dir / audio_pub, pub_dir / bg_pub, props_file, *copied_prods):
                p.unlink(missing_ok=True)

        meta_out = job_dir / "metadata.txt"
        lines = [
            f"Title: {sb.metadata.title}",
            "",
            f"Description:\n{sb.metadata.description}",
            "Voice: Local Kokoro TTS (am_adam; Apache-2.0)",
            "Sound effects: FinReel procedural effects generated locally (CC0-1.0)",
        ]
        if sync_data.get("music_title"):
            lines.append(f"Music: {sync_data['music_title']} ({sync_data.get('music_url', '')})")
            if sync_data.get("music_license"):
                lines.append(f"Music license: {sync_data['music_license']}")
            if sync_data.get("music_attribution"):
                lines.append(f"Music attribution: {sync_data['music_attribution']}")
        if cut_meta.get("bg_attribution"):
            lines.append(f"Background: {cut_meta['bg_attribution']}")
        for cred in cut_meta.get("online_credits", []):
            lines.append(f"Scene Image: {cred}")
        if getattr(sb, "sources", None):
            lines.append(f"Sources: {', '.join(sb.sources)}")
        lines.append("Voice Disclosure: Narration generated locally with Kokoro TTS (am_adam; Apache-2.0).")
        lines.append("Educational only, not investment advice.")
        lines.append("Upload Reminder: Check YouTube's 'Altered or synthetic content' disclosure toggle if applicable.")
        meta_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {"video_path": str(vid_out), "metadata_path": str(meta_out)}

    raise ValueError(f"Unknown stage: {stage}")


class JobWorker:
    """Single-threaded sequential background worker (one job at a time, resumes from cache)."""

    def __init__(
        self,
        db: JobDatabase,
        stage_runner: StageRunner | None = None,
        poll_interval_s: float = 0.25,
    ) -> None:
        self.db = db
        self.stage_runner = stage_runner or default_stage_runner
        self.poll_interval_s = poll_interval_s
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="finreel-worker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def process_one_job(self) -> bool:
        """Pick the next pending/interrupted job and run remaining stages sequentially."""
        job = self.db.next_pending_job()
        if job is None:
            return False

        job_id = job["id"]
        job_dir = Path(job["job_dir"])
        last_done = job.get("last_completed_stage") or ""
        start_idx = STAGES.index(last_done) + 1 if last_done in STAGES else 0
        settings = self.db.get_settings()

        with KeepAwakeGuard():
            try:
                final_paths: dict[str, str] = {}
                for stage in STAGES[start_idx:]:
                    if self._stop_event.is_set():
                        return True
                    self.db.update_job(job_id, status=stage, error="")
                    if _stage_artifact_exists(stage, job_dir):
                        self.db.update_job(job_id, last_completed_stage=stage)
                        continue
                    res = self.stage_runner(stage, self.db.get_job(job_id) or job, settings)
                    if res:
                        final_paths.update(res)
                    self.db.update_job(job_id, last_completed_stage=stage)
                    latest = self.db.get_job(job_id) or job
                    if stage == "script" and int(latest.get("plan_only") or 0) == 1:
                        self.db.update_job(job_id, status="planned", error="")
                        return True

                vid_p = final_paths.get("video_path") or str(job_dir / "video.mp4")
                meta_p = final_paths.get("metadata_path") or str(job_dir / "metadata.txt")
                self.db.update_job(
                    job_id,
                    status="done",
                    error="",
                    video_path=vid_p,
                    metadata_path=meta_p,
                )
            except Exception as exc:
                self.db.update_job(
                    job_id,
                    status="failed",
                    error=format_friendly_error(exc),
                )
        return True

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            did_work = self.process_one_job()
            if not did_work:
                time.sleep(self.poll_interval_s)
