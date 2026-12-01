"""Phase 4C: photo schedule, full-canvas visual scenes, voice polish v2, persona v2.

Photo schedule (3 slots, ≤ 33% total):
  s01  opening photo  (hook, framing A – large centered)
  s05  middle  photo  (pivot, framing B – offset tight crop)
  s09  closing photo  (takeaway + CTA, framing C – wide)
  All other sentences: scene_mode="visual" (full-canvas, no photo).

Voice polish v2: EQ + 2:1 compressor + two-pass loudnorm I=-14 LRA=7.
Persona v2 notes (applied via text choices, not engine params – TinyTTS has fixed speed):
  hook  / photo   : shorter sentences, conversational (warm)
  concept/ visual : one idea per sentence, no fillers
  numbers/ visual : slow-down achieved by explicit digit pronunciation in Telugu
  cta   / photo   : warm sign-off, ≤5-word signature close

RD formula single source of truth: fd_rd_future_value(5000, 6.5, 10, compounding="quarterly", timing="start").
Previous metadata string had a stale ₹8,42,418 (end-of-month value). Now uses rd_fmt dynamically.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from src.pipeline.motion_qa import (
    detect_cutout_face_box,
    pick_non_repeating_seed,
    plan_transitions,
    save_transition_strips,
    verify_no_overlapping_text_transitions,
    verify_photo_face_framing,
    write_qa_motion_report,
)
from src.pipeline.sync import (
    SentenceSpec,
    synthesize_synced_reel,
    write_sync_report,
)
from src.script.finance import fd_rd_future_value, inflation_adjusted_value, sip_future_value
from src.script.schema import REQUIRED_DISCLAIMER
from src.script.validators import (
    validate_beat_visual_numbers,
    validate_fd_rd_consistency,
    validate_no_unsupported_claims,
)
from src.voice.audio_library import (
    format_attribution_block,
    load_licensed_library,
    select_music_track,
)
from src.voice.audio_qa import enforce_audio_gate, measure_audio_qa, measure_mp4_ebur128
from src.voice.engine import IndicTinyTtsEngine
from src.voice.music_sync import detect_beat_grid, mix_voice_music_sfx
from src.voice.audition import _decode_to_mono_24k, estimate_bpm_and_confidence
from src.voice.sfx import render_sfx_track


# ---------------------------------------------------------------------------
# Finance calculations – single source of truth
# ---------------------------------------------------------------------------

def _finance():
    sip    = sip_future_value(5000, 12.0, 10, timing="start")
    sip_y1 = sip_future_value(5000, 12.0,  1, timing="start")
    sip_y5 = sip_future_value(5000, 12.0,  5, timing="start")
    rd     = fd_rd_future_value(5000, 6.5, 10, compounding="quarterly", timing="start")
    inf    = inflation_adjusted_value(100000, 6.0, 10)
    return sip, sip_y1, sip_y5, rd, inf


# ---------------------------------------------------------------------------
# 9-sentence storyboard with Phase 4C photo schedule
# ---------------------------------------------------------------------------

def build_sip_vs_rd_specs():
    sip, sip_y1, sip_y5, rd, inf = _finance()

    sip_val  = sip.result["future_value"]        # 1_161_695
    yr1_val  = sip_y1.result["future_value"]     # 64_047
    yr5_val  = sip_y5.result["future_value"]     # 412_432
    rd_val   = rd.result["future_value"]         # 844_940  (start-of-month, quarterly)
    rd_fmt   = rd.result["future_value_formatted"]
    sip_fmt  = sip.result["future_value_formatted"]
    invested = sip.result["total_invested"]      # 600_000
    inf_val  = inf.result["purchasing_power_today_rs"]  # 55_839
    inf_pct  = round((inf_val / 100_000.0) * 100)       # 56

    allowed = {
        1.0, 2.0, 4.0, 5.0, 6.0, 10.0, 12.0, 6.5, 120.0, 5000.0, 100_000.0,
        float(inf_pct), float(sip_val), float(yr1_val), float(yr5_val),
        float(rd_val), float(invested), float(inf_val), 0.6, 4.1, 8.4, 11.6,
    }

    specs = [
        # ── s01 PHOTO A – hook ──────────────────────────────────────────────
        SentenceSpec(
            sentence_id="s01",
            beat="hook",
            voice_text="నెలకు ఐదు వేల రూపాయలు పదేళ్లు పెడితే ఎంత తేడా వస్తుందో తెలుసా?",
            caption="₹5,000/mo for 10 years?",
            header="SIP vs RD",
            tag="10 YRS",
            component="BigNumber",
            data={"label": "₹5,000/mo for 10 years", "sublabel": "Let us compare RD and SIP"},
            photo_mode="full_zoom",
            scene_mode="photo",
            speed=1.03,
            gain_db=0.0,
            pause_after_s=0.18,
            split_caption="Bank RD vs Equity SIP",
        ),
        # ── s02 VISUAL – problem ─────────────────────────────────────────────
        SentenceSpec(
            sentence_id="s02",
            beat="problem",
            voice_text="ఆరు శాతం ఇన్ఫ్లేషన్ తో పదేళ్లలో కొనుగోలు శక్తి యాభై ఆరు శాతానికి తగ్గుతుంది.",
            caption="56% buying power left",
            header="Inflation Impact",
            tag="6% P.A.",
            component="ProgressRing",
            data={"percent": inf_pct, "label": "Buying power left", "sublabel": "At 6% annual inflation, 10 years"},
            photo_mode="full_zoom",
            scene_mode="visual",
            gain_db=0.0,
            split_component="MythFact",
            split_data={"myth": "₹1,00,000 stays worth ₹1,00,000", "fact": "Worth ₹55,839 in 10 yrs at 6% inflation"},
            split_caption="₹1,00,000 → ₹55,839",
        ),
        # ── s03 VISUAL – concept ─────────────────────────────────────────────
        SentenceSpec(
            sentence_id="s03",
            beat="concept",
            voice_text="ఇక్కడ ఎఫ్డీ అంటే ఒకేసారి పెట్టే మొత్తం, ఆర్డీ అంటే నెలవారీ డిపాజిట్.",
            caption="FD = lump sum. RD = monthly.",
            header="Know The Terms",
            tag="BASICS",
            component="TermCard",
            data={"term": "RD vs FD", "expansion": "Monthly vs Lump Sum", "meaning": "RD = recurring monthly; FD = one-time lump sum"},
            photo_mode="parallax",
            scene_mode="visual",
            gain_db=0.0,
            split_component="ComparisonTable",
            split_data={
                "headers": ["Type", "Deposit", "Return"],
                "rows": [
                    ["FD", "One-time", "Fixed"],
                    ["RD", "Monthly", "Fixed"],
                    ["SIP", "Monthly", "Market-linked"],
                ],
            },
            split_caption="FD vs RD vs SIP",
        ),
        # ── s04 VISUAL – concept ─────────────────────────────────────────────
        SentenceSpec(
            sentence_id="s04",
            beat="concept",
            voice_text="అదే ఎస్ఐపీ అంటే ప్రతి నెల మ్యూచువల్ ఫండ్స్ లో క్రమంగా పెట్టడం. దీనివల్ల కాంపౌండింగ్ పని చేస్తుంది.",
            caption="SIP = Monthly Investing",
            header="What is SIP?",
            tag="CONCEPT",
            component="FlowDiagram",
            data={
                "nodes": [
                    {"label": "Monthly", "sub": "Start of mo"},
                    {"label": "Units", "sub": "Market-linked"},
                    {"label": "Growth", "sub": "Compounding", "highlight": True},
                ]
            },
            photo_mode="full_zoom",
            scene_mode="visual",
            gain_db=0.0,
            split_component="TermCard",
            split_data={"term": "SIP", "expansion": "Systematic Investment Plan", "meaning": "Small monthly steps compound over 10+ years"},
            split_caption="Compounding needs time",
        ),
        # ── s05 PHOTO B – pivot question (centered near 50% of video) ───────
        SentenceSpec(
            sentence_id="s05",
            beat="example",
            voice_text="ఇప్పుడు అసలు తేడా చూడండి. ఆర్డీ కి ఎస్ఐపీ కి ఎంత వ్యత్యాసం వస్తుంది?",
            caption="Here is the real question...",
            header="The Real Question",
            tag="PIVOT",
            component="BigNumber",
            data={"label": "RD vs SIP", "sublabel": "10 year comparison"},
            photo_mode="parallax",
            scene_mode="photo",
            speed=1.0,
            pause_after_s=0.16,
            split_caption="How big is the 10-year gap?",
        ),
        # ── s06 VISUAL – example numbers ─────────────────────────────────────
        SentenceSpec(
            sentence_id="s06",
            beat="example",
            voice_text="ఆరు పాయింట్ ఐదు శాతం ఆర్డీ లో ఎనిమిది లక్షల నలభై నాలుగు వేల రూపాయలు అవుతాయి.",
            caption=f"RD 6.5% = {rd_fmt}",
            header="Bank RD (6.5%)",
            tag="QUARTERLY",
            component="MoneyStack",
            data={
                "stacks": [
                    {"label": "Invested", "amount": "₹6.0L", "notes": 4},
                    {"label": "RD 6.5%", "amount": rd_fmt, "notes": 6, "highlight": True},
                ],
                "note": "6.5% p.a. quarterly compounding, start of month",
            },
            photo_mode="parallax",
            scene_mode="visual",
            speed=0.99,
            pause_after_s=0.16,
            split_component="BarChart",
            split_data={
                "items": [
                    {"label": "Invested", "value": invested, "displayValue": "₹6.0L"},
                    {"label": "RD 6.5%", "value": rd_val, "displayValue": "₹8.4L", "highlight": True},
                ],
                "caption": "Fixed bank RD over 10 years",
            },
            split_caption="₹6.0L → ₹8.4L in RD",
        ),
        # ── s07 VISUAL – example numbers ─────────────────────────────────────
        SentenceSpec(
            sentence_id="s07",
            beat="example",
            voice_text="అదే పన్నెండు శాతం అంచనాతో ఎస్ఐపీ లో పదకొండు లక్షల అరవై ఒక్క వేల రూపాయలు అవ్వచ్చు.",
            caption=f"₹5,000/mo @ 12% = {sip_fmt}",
            header="SIP (12% Assumed)",
            tag="ILLUSTRATIVE",
            component="CalculatorPanel",
            data={
                "inputs": [
                    {"label": "MONTHLY", "value": "₹5,000"},
                    {"label": "RATE", "value": "12% p.a."},
                    {"label": "TENURE", "value": "10 Yrs"},
                ],
                "resultLabel": "Potential SIP",
                "resultValue": sip_val,
                "assumption": "Start of each month, market-linked, not guaranteed",
            },
            photo_mode="full_zoom",
            scene_mode="visual",
            speed=0.99,
            pause_after_s=0.16,
            split_component="LineChart",
            split_data={
                "points": [
                    {"year": "Yr 1", "value": yr1_val, "display": "₹0.6L"},
                    {"year": "Yr 5", "value": yr5_val, "display": "₹4.1L"},
                    {"year": "Yr 10", "value": sip_val, "display": "₹11.6L"},
                ],
                "caption": "12% assumed (not guaranteed)",
            },
            split_caption="₹0.6L → ₹4.1L → ₹11.6L",
        ),
        # ── s08 VISUAL – comparison ───────────────────────────────────────────
        SentenceSpec(
            sentence_id="s08",
            beat="example",
            voice_text="ఎనిమిది పాయింట్ నాలుగు లక్షల ఆర్డీ తో పదకొండు పాయింట్ ఆరు లక్షల ఎస్ఐపీ ని పోల్చండి.",
            caption="₹8.4L RD vs ₹11.6L SIP",
            header="10-Year Comparison",
            tag="RD vs SIP",
            component="BarChart",
            data={
                "items": [
                    {"label": "RD 6.5%", "value": rd_val, "displayValue": "₹8.4L"},
                    {"label": "SIP 12%", "value": sip_val, "displayValue": "₹11.6L", "highlight": True},
                ],
                "caption": "Start of each month, illustrative, not guaranteed.",
            },
            photo_mode="parallax",
            scene_mode="visual",
            split_component="Comparison",
            split_data={
                "left":  {"title": "RD 6.5%", "metric": "₹8.4L", "note": "Fixed bank return"},
                "right": {"title": "SIP 12%", "metric": "₹11.6L", "note": "Market-linked*", "winner": True},
            },
            split_caption="Compare risk & return",
        ),
        # ── s09 PHOTO C – takeaway + CTA ──────────────────────────────────────
        SentenceSpec(
            sentence_id="s09",
            beat="cta",
            voice_text="ఇది కేవలం అవగాహన కోసం మాత్రమే. మరిన్ని చిట్కాలకు ఫాలో అవ్వండి.",
            caption="Let us learn, together.",
            header="Educational Only",
            tag="FOLLOW",
            component="StepList",
            data={
                "steps": [
                    {"num": "1", "title": "Educational only", "detail": "Not investment advice"},
                    {"num": "2", "title": "Follow for more", "detail": "Telugu finance every week"},
                ]
            },
            photo_mode="full_zoom",
            scene_mode="photo",
            speed=0.97,
            split_caption="Follow for Telugu finance",
        ),
    ]
    return specs, allowed, rd_fmt, sip_fmt, rd_val


# ---------------------------------------------------------------------------
# Render helpers
# ---------------------------------------------------------------------------

def _master_mp4_audio(mp4_path: Path) -> None:
    """Two-pass loudnorm the exported MP4 audio stream to -14.0 LUFS, TP <= -1.6 dBFS (AAC 192k, -c:v copy)."""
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
        ["ffmpeg", "-y", "-i", str(mp4_path), "-c:v", "copy", "-af", af2, "-c:a", "aac", "-b:a", "192k", str(tmp_mp4)],
        check=True, capture_output=True,
    )
    tmp_mp4.replace(mp4_path)


def _run_remotion(props_rel: str, out_rel: str) -> float:
    """Run Remotion render with paths relative to the video/ cwd."""
    t0 = time.perf_counter()
    subprocess.run(
        [
            "npx.cmd", "remotion", "render",
            "src/index.ts", "SyncedReel",
            out_rel,
            f"--props={props_rel}",
            "--audio-bitrate=192k",
            "--concurrency=3",
            "--overwrite",
        ],
        cwd="video",
        check=True,
    )
    return time.perf_counter() - t0


def _build_props(
    sync_res,
    seed: int,
    audio_name: str,
    show_safe_area_guide: bool = False,
    transition_pair: tuple[str, str] = ("push", "slide-up"),
    transitions_by_id: dict[str, str] | None = None,
    cutout_face_box: dict[str, float] | None = None,
) -> dict:
    tmap = transitions_by_id or {}
    repo_root = Path(__file__).resolve().parent
    bg_name = "bg_photo.jpg" if (repo_root / "video" / "public" / "bg_photo.jpg").is_file() else None
    props = {
        "cutoutSrc": "me_cutout_hq.png",
        "audioSrc": audio_name,
        "seed": seed,
        "durationInFrames": sync_res.total_frames,
        "captionLanguage": "en",
        "headlineLanguage": "en",
        "showCornerAvatar": True,
        "cornerAvatarPosition": "top-left",
        "showSafeAreaGuide": show_safe_area_guide,
        "channelName": "@FinReelTelugu",
        "transitionPair": list(transition_pair),
        "loopFriendlyEnding": False,
        "cutoutFaceBox": cutout_face_box or {"centerYFrac": 0.471, "centerXFrac": 0.554},
        "beats": [
            {
                "sentenceId": b.sentence_id,
                "beat": b.beat,
                "startFrame": b.start_frame,
                "endFrame": b.end_frame,
                "caption": b.caption,
                "disclaimer": "Educational only, not investment advice",
                "header": b.header,
                "tag": b.tag,
                "component": b.component,
                "data": b.data,
                "photoMode": b.photo_mode,
                "sceneMode": b.scene_mode,
                "transitionIn": tmap.get(b.sentence_id),
            }
            for b in sync_res.beats
        ],
    }
    if bg_name:
        props["photoBackgroundSrc"] = bg_name
    return props


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    specs, allowed, rd_fmt, sip_fmt, rd_val = build_sip_vs_rd_specs()

    full_en_ctx = " ".join(s.caption + " " + str(s.data) for s in specs)
    validate_no_unsupported_claims(full_en_ctx)
    validate_fd_rd_consistency(" ".join(s.caption for s in specs), monthly_deposit=True)
    for s in specs:
        validate_beat_visual_numbers(f"{s.voice_text} {s.caption}", s.data, allowed)

    out_dir = Path("outputs/sip_vs_rd")
    out_dir.mkdir(parents=True, exist_ok=True)

    engine = IndicTinyTtsEngine(voice="male", speed=1.0, seed=0, pause_seconds=0.18, max_sentences_per_chunk=1)

    # ── Phase 4E render (clean voice stem + render gate + SFX + optional music + qa_audio.md) ──
    used_tracks = []
    for label, polish_v2 in [("v2", True)]:
        audio_name = f"sip_vs_rd_voice_{label}.wav"
        stem_wav   = Path(f"video/public/sip_vs_rd_voice_stem_{label}.wav")
        sfx_wav    = Path(f"video/public/sip_vs_rd_sfx_{label}.wav")
        pub_wav    = Path(f"video/public/{audio_name}")
        vid_out    = out_dir / f"video_{label}.mp4"
        report_out = out_dir / f"sync_report_{label}.md"

        print(f"\n── Phase 4E Rendering {label} ────────────────────────")

        # Load licensed music by title & Freesound ID (691837: Easy Going Music Loop), never by list index
        music_tracks, music_warnings = load_licensed_library("music")
        for w in music_warnings:
            print(f"Music license warning: {w}")
        selected_music = next(
            (t for t in music_tracks if "691837" in t.source_url or t.title == "Easy Going Music Loop"),
            None,
        ) or select_music_track(music_tracks, preferred_bpm=(90.0, 100.0), mood="calm")
        beat_grid: list[float] | None = None
        if selected_music is not None:
            used_tracks.append(selected_music)
            import tempfile as _tf
            with _tf.TemporaryDirectory() as _td:
                _arr, _sr = _decode_to_mono_24k(selected_music.audio_path, Path(_td) / "bpm_check.wav", max_seconds=45.0)
                _bpm, _conf, _amb = estimate_bpm_and_confidence(_arr, _sr)
            print(f"Active music: {selected_music.title} ({selected_music.source_url}) | BPM={_bpm}, conf={_conf:.2f} ({_amb})")
            if _conf >= 0.85:
                beat_grid = detect_beat_grid(selected_music.audio_path, bpm_hint=_bpm)
            music_source_label = f"{selected_music.title} ({_bpm} BPM, conf {_conf:.2f})"
        else:
            music_source_label = "None (no licensed track in music/; rendered without music)"
            print(music_source_label)

        sync_res = synthesize_synced_reel(
            specs, engine, stem_wav, fps=30, pause_seconds=0.18,
            voice_polish_v2=polish_v2,
            beat_grid=beat_grid,
        )
        if beat_grid is None:
            beat_grid = [round(i * (60.0 / 96.0), 3) for i in range(int(sync_res.total_seconds / (60.0 / 96.0)) + 2)]

        # Gate 1: Voice stem QA (tone <= -35 dB, LUFS in [-17, -13], TP <= -1.5 dBFS)
        voice_qa = measure_audio_qa(stem_wav)
        enforce_audio_gate(voice_qa, is_voice_stem=True)
        print(
            f"Voice stem QA: LUFS={voice_qa.lufs:.2f}, LRA={voice_qa.lra:.2f}, "
            f"TP={voice_qa.true_peak_dbfs:.2f}, 7.8k_share={voice_qa.tone_band_share_db:.1f} dB, "
            f"peak={voice_qa.strongest_peak_hz:.1f} Hz, clips={voice_qa.clipping_count}"
        )

        # Check middle photo slot center vs 50% of total_seconds
        mid_beats = [b for b in sync_res.beats if b.sentence_id.startswith("s05")]
        if mid_beats:
            mid_center = (mid_beats[0].start_sec + mid_beats[-1].end_sec) / 2.0
            half_total = sync_res.total_seconds / 2.0
            print(
                f"Middle photo slot: {mid_beats[0].start_sec:.2f}s–{mid_beats[-1].end_sec:.2f}s "
                f"(center={mid_center:.2f}s vs 50%={half_total:.2f}s, delta={mid_center - half_total:+.2f}s)"
            )

        # Music already loaded & beat-snapped above

        palette_id, motion_seed = pick_non_repeating_seed("caches/seed_history.json")
        transition_pair = ("push", "slide-up")
        transitions = plan_transitions(sync_res.beats, transition_pair=transition_pair, seed=motion_seed, max_types=4)
        verify_no_overlapping_text_transitions(sync_res.beats, transitions)
        tmap = {t.to_id: t.transition_type for t in transitions}
        tr_by_to = {t.to_id: t for t in transitions}

        # Build SFX events aligned so peak lands at transition midpoint (>= 12 dB below voice peaks)
        sfx_events_in: list[tuple[float, str]] = [(0.15, "riser")]
        for i, b in enumerate(sync_res.beats):
            if i == 0:
                continue
            tr = tr_by_to.get(b.sentence_id)
            mid_t = (tr.time_s + tr.duration_s * 0.5) if tr else b.start_sec
            t_type = tr.transition_type if tr else "slide-up"
            if t_type in ("zoom-through", "push", "iris"):
                sfx_events_in.append((mid_t, "whoosh"))
            elif t_type in ("wipe", "flip"):
                sfx_events_in.append((mid_t, "swipe"))
            elif t_type == "mask" or b.component in ("BigNumber", "CalculatorPanel", "ProgressRing"):
                sfx_events_in.append((mid_t, "tick"))
            else:
                sfx_events_in.append((mid_t, "pop"))
        sfx_events_in.append((max(0.0, sync_res.total_seconds - 0.90), "sting"))

        _, placed_sfx = render_sfx_track(
            sync_res.total_seconds,
            sfx_events_in,
            voice_peak_dbfs=voice_qa.true_peak_dbfs,
            out_wav_path=sfx_wav,
        )
        # Write sfx_map.json and assert each SFX peak is >= 12 dB below voice peak
        sfx_map = []
        for ev in placed_sfx:
            assert ev.peak_dbfs <= voice_qa.true_peak_dbfs - 12.0, (
                f"SFX {ev.kind} peak {ev.peak_dbfs} exceeds voice_peak-12dB ({voice_qa.true_peak_dbfs - 12.0:.1f})"
            )
            sfx_map.append({
                "event": ev.kind,
                "file": str(ev.wav_path),
                "start_time_s": ev.time_s,
                "peak_dbfs": ev.peak_dbfs,
                "source": ev.source,
            })
        (out_dir / "sfx_map.json").write_text(json.dumps(sfx_map, indent=2), encoding="utf-8")

        # Master voice + SFX + optional sidechain-ducked music
        mix_voice_music_sfx(
            stem_wav,
            pub_wav,
            sfx_wav=sfx_wav,
            music_wav=selected_music.audio_path if selected_music else None,
        )

        # Gate 2: Final mix QA
        mix_qa = measure_audio_qa(pub_wav)
        enforce_audio_gate(mix_qa, is_voice_stem=False)
        print(
            f"Final mix QA: LUFS={mix_qa.lufs:.2f}, LRA={mix_qa.lra:.2f}, "
            f"TP={mix_qa.true_peak_dbfs:.2f}, 7.8k_share={mix_qa.tone_band_share_db:.1f} dB, "
            f"clips={mix_qa.clipping_count}"
        )

        # Write qa_audio.md
        qa_lines = [
            "# FinReel Audio QA Report (Phase 4E)",
            "",
            f"- **Music Track:** {music_source_label}",
            f"- **Voice Stem:** `{voice_qa.lufs:.2f} LUFS`, `LRA {voice_qa.lra:.2f} LU`, "
            f"`TP {voice_qa.true_peak_dbfs:.2f} dBFS`, `7.7-7.9 kHz share {voice_qa.tone_band_share_db:.1f} dB`, "
            f"`peak {voice_qa.strongest_peak_hz:.1f} Hz`, `clips={voice_qa.clipping_count}`",
            f"- **Final Mix:** `{mix_qa.lufs:.2f} LUFS`, `LRA {mix_qa.lra:.2f} LU`, "
            f"`TP {mix_qa.true_peak_dbfs:.2f} dBFS`, `7.7-7.9 kHz share {mix_qa.tone_band_share_db:.1f} dB`, "
            f"`peak {mix_qa.strongest_peak_hz:.1f} Hz`, `clips={mix_qa.clipping_count}`",
            "",
            "## Cut Offsets vs Nearest 96 BPM Beat",
            "| Beat ID | Cut Time (s) | Nearest Beat (s) | Offset (s) |",
            "| :--- | :---: | :---: | :---: |",
        ]
        for b in sync_res.beats:
            nb = min(beat_grid, key=lambda bt: abs(bt - b.start_sec))
            qa_lines.append(f"| `{b.sentence_id}` | {b.start_sec:.2f} | {nb:.2f} | {b.start_sec - nb:+.3f} |")
        qa_lines += [
            "",
            "## SFX Events (>= 1.5s spacing, <= voice_peak - 14 dB)",
            "| Time (s) | Kind | Peak (dBFS) | Source |",
            "| :---: | :--- | :---: | :--- |",
        ]
        for ev in placed_sfx:
            qa_lines.append(f"| {ev.time_s:.2f} | `{ev.kind}` | {ev.peak_dbfs:.1f} | `{ev.wav_path}` |")
        qa_lines += [
            "",
            "## License List",
            f"- **Voice:** Indic Tiny TTS: Telugu (`CC-BY-4.0` + `MIT`), trained on AI4Bharat Rasa (`CC-BY-4.0`).",
            "- **Procedural SFX:** Self-generated in code (`CC0-1.0`, `caches/sfx/*.license.json`).",
        ]
        if used_tracks:
            for t in used_tracks:
                qa_lines.append(f"- **Music:** {t.title} by {t.artist} ({t.license_name}) — {t.source_url} ({t.downloaded_on})")
        else:
            qa_lines.append("- **Music:** None (no licensed track in `music/`).")
        (out_dir / "qa_audio.md").write_text("\n".join(qa_lines) + "\n", encoding="utf-8")

        write_sync_report(sync_res, report_out)

        from src.vision.bg_library import load_background_library, select_background_from_library
        lib_entries = load_background_library("assets/backgrounds")
        if lib_entries:
            import shutil as _shutil
            winner_bg, top3_bg, sheet_p = select_background_from_library(
                "SIP vs RD 10 years bank savings stock market",
                library_dir="assets/backgrounds",
                qa_dir=out_dir / "qa_backgrounds",
            )
            _shutil.copy2(winner_bg.entry.image_path, Path("video/public/bg_photo.jpg"))
            _shutil.copy2(winner_bg.entry.license_path, Path("video/public/bg_photo.license.json"))
            print(f"Selected local library background: {winner_bg.entry.image_id} ({winner_bg.entry.width}x{winner_bg.entry.height}, score={winner_bg.score}/100) | sheet={sheet_p}")

        cutout_box = detect_cutout_face_box("video/public/me_cutout.png")
        props = _build_props(
            sync_res,
            seed=motion_seed,
            audio_name=audio_name,
            show_safe_area_guide=False,
            transition_pair=transition_pair,
            transitions_by_id=tmap,
            cutout_face_box=cutout_box,
        )
        props_path = Path("video/out/sip_vs_rd_props.json")
        props_path.parent.mkdir(parents=True, exist_ok=True)
        props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")

        props_rel = "out/sip_vs_rd_props.json"
        out_rel   = f"../outputs/sip_vs_rd/video_{label}.mp4"
        render_s = _run_remotion(props_rel, out_rel)
        _master_mp4_audio(vid_out)
        print(f"Rendered {vid_out} in {render_s:.1f}s (palette={palette_id}, seed={motion_seed})")

        # Phase 4G: verify exported MP4 audio via ebur128 + photo face framing + duration <= 50.0s
        if sync_res.total_seconds > 50.0:
            raise ValueError(f"Duration {sync_res.total_seconds:.2f}s exceeds 50.0s cap")
        mp4_ebur = measure_mp4_ebur128(vid_out)
        print(
            f"Exported MP4 ebur128: LUFS={mp4_ebur['lufs']:.2f}, LRA={mp4_ebur['lra']:.2f}, "
            f"TP={mp4_ebur['true_peak_dbfs']:.2f} dBFS"
        )
        if not (-14.5 <= mp4_ebur["lufs"] <= -13.5):
            raise ValueError(f"MP4 LUFS {mp4_ebur['lufs']} outside [-14.5, -13.5]")
        if mp4_ebur["true_peak_dbfs"] > -1.5:
            raise ValueError(f"MP4 true peak {mp4_ebur['true_peak_dbfs']} > -1.5 dBFS")

        photo_samples = [
            ("opening_A", 1.2),
            ("pivot_B", float((mid_beats[0].start_sec + mid_beats[-1].end_sec) / 2.0) if mid_beats else 24.5),
            ("closing_C", max(1.0, sync_res.total_seconds - 1.2)),
        ]
        face_checks = verify_photo_face_framing(vid_out, photo_samples)
        print("Photo face framing QA:", face_checks)
        verify_no_overlapping_text_transitions(sync_res.beats, transitions, video_path=vid_out)

        # Auto-generated 1080x1920 cover image
        cover_props_path = Path("video/out/sip_vs_rd_cover_props.json")
        cover_props_path.write_text(
            json.dumps(
                {
                    "cutoutSrc": "me_cutout_hq.png",
                    "tag": "10 YRS",
                    "bigNumber": "₹11.6L",
                    "title": "Bank RD vs Equity SIP",
                    "subtitle": f"₹5,000/mo • RD {rd_fmt} vs SIP {sip_fmt}",
                    "channelName": "@FinReelTelugu",
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        subprocess.run(
            [
                "npx.cmd", "remotion", "still",
                "src/index.ts", "CoverCard",
                "../outputs/sip_vs_rd/cover.png",
                "--frame=0",
                "--props=out/sip_vs_rd_cover_props.json",
                "--overwrite",
            ],
            cwd="video",
            check=True,
        )

        # Safe-area guide still render on a visual scene (frame 240 ~ 8s)
        guide_props = _build_props(sync_res, seed=motion_seed, audio_name=audio_name, show_safe_area_guide=True)
        guide_props_path = Path("video/out/sip_vs_rd_guide_props.json")
        guide_props_path.write_text(json.dumps(guide_props, ensure_ascii=False), encoding="utf-8")
        subprocess.run(
            [
                "npx.cmd", "remotion", "still",
                "src/index.ts", "SyncedReel",
                "../outputs/sip_vs_rd/safe_area_guide.png",
                "--frame=240",
                "--props=out/sip_vs_rd_guide_props.json",
                "--overwrite",
            ],
            cwd="video",
            check=True,
        )
        props_path.unlink(missing_ok=True)
        cover_props_path.unlink(missing_ok=True)
        guide_props_path.unlink(missing_ok=True)

        # Save transition strips to outputs/sip_vs_rd/qa_motion/
        sample_frames_out = save_transition_strips(vid_out, transitions, out_dir / "qa_motion")

        write_qa_motion_report(
            sync_res,
            transitions,
            palette_id=palette_id,
            motion_seed=motion_seed,
            sample_frames=sample_frames_out,
            out_path=out_dir / "qa_motion.md",
        )

    # ── Metadata (single source of truth for numbers + license attributions) ──
    attr_block = format_attribution_block(used_tracks)
    bg_license = Path(__file__).resolve().parent / "video" / "public" / "bg_photo.license.json"
    if bg_license.is_file():
        bg_meta = json.loads(bg_license.read_text(encoding="utf-8"))
        bg_line = f"Background: {bg_meta.get('attribution', '')} ({bg_meta.get('page_url', '')})"
        attr_block = f"{attr_block}\n{bg_line}" if attr_block else bg_line
    attr_section = f"\n{attr_block}" if attr_block else ""
    # RD formula: fd_rd_future_value(5000, 6.5, 10, compounding="quarterly", timing="start")
    # Result: rd_fmt (computed above, NOT hardcoded)
    meta_txt = out_dir / "metadata.txt"
    meta_txt.write_text(
        f"Title: ₹5,000/mo for 10 Years: Bank RD vs SIP Compared\n\n"
        f"Description:\n"
        f"Compare a ₹5,000 monthly Bank RD (6.5% p.a., quarterly compounding, start-of-month = {rd_fmt}) "
        f"against a monthly SIP (12% p.a. assumed = {sip_fmt}), "
        f"invested at the start of each month for 10 years.\n"
        f"RD formula: fd_rd_future_value(monthly=5000, rate=6.5%, years=10, "
        f"compounding=quarterly, timing=start) → {rd_fmt}\n"
        f"Voice: Indic Tiny TTS: Telugu (Sulabh Katiyar, CC-BY-4.0) trained on AI4Bharat Rasa (CC-BY-4.0).{attr_section}\n"
        f"{REQUIRED_DISCLAIMER}\n\n"
        f"Hashtags:\n#SIPvsRD #TeluguFinance #PersonalFinance #Compounding #FinancialLiteracy #MoneyBasics\n",
        encoding="utf-8",
    )
    print(f"\nmetadata.txt written. RD value = {rd_fmt}")
    print("DONE – check outputs/sip_vs_rd/ for video_v1.mp4, video_v2.mp4, sync_report_v1.md, sync_report_v2.md")


if __name__ == "__main__":
    main()
