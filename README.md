# FinReel — Local CPU-Only Telugu Finance Reel Studio

FinReel is a local-first studio for generating **Telugu personal-finance vertical videos (9:16 Reels / YouTube Shorts)** with deterministic financial math, synced Telugu voice narration, animated Remotion motion graphics, and a web-based preview & render queue.

## Key Features
- **Story & Math/SIP Script Generation (`src/script/`):**
  - Dual modes: **Story** (curiosity hooks + narrative beats) and **Math / SIP** (deterministic SIP, RD, FD, and EMI calculations via `src/script/finance.py`).
  - Strict compliance & accuracy validators (`src/script/validators.py`): Indian number grouping (`1,80,000`), respectful Telugu register, banned-phrase sanitization, and automatic LLM model fallback (`src/script/llm.py`).
- **Telugu Voice, SFX & Audio Mixing (`src/voice/`):**
  - Local CPU Telugu TTS (`IndicTinyTtsEngine`) with chunk caching, loudness mastering (`-14.0 LUFS`), synchronized SFX (`riser`, `whoosh`, `swipe`, `pop`), and optional background music (`None`, `Auto`, or manual track selection).
- **Motion Graphics & Remotion Rendering (`video/src/`):**
  - 16 animated Remotion card components (`BigNumber`, `BarChart`, `LineChart`, `Comparison`, `CalculatorPanel`, `FlowDiagram`, `Checklist`, `StepList`, `Timeline`, `MythFact`, `StoryVisualCard`, etc.).
  - 6 caption styles (default `bold-stroke` clean outline), 0–3s creator portrait hook with background cutout (`rembg`), and a persistent educational watermark (`"Educational purposes only • Not investment advice"`).
- **Local Studio Web UI (`src/app/`):**
  - FastAPI + SQLite job queue (`src/app/server.py`, `src/app/worker.py`, `src/app/db.py`) with live progress, stage-level retry/resume, manual background/music selection, video preview, and disk cleanup.

## Requirements
- **Python:** `3.10` (`>=3.10,<3.11`)
- **Node.js & npm:** Required for Remotion rendering in `video/`
- **FFmpeg:** Installed and available on `PATH`

## Quick Setup
1. **Configure environment variables:**
   ```bash
   cp .env.example .env
   # Add your GEMINI_API_KEY (and/or GROQ_API_KEY) inside .env
   ```
2. **Install Python dependencies (with `uv` or `pip`):**
   ```bash
   uv sync
   ```
3. **Install Remotion video dependencies:**
   ```bash
   cd video
   npm install
   ```

## Running FinReel Local Studio
```bash
python -m src.app.server
```
Then open **http://127.0.0.1:8000** in your browser.

## Running Tests & Type Checks
```bash
# Python test suite
pytest -q

# Remotion TypeScript check
cd video
npx tsc --noEmit
```
