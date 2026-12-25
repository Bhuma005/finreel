# FinReel — English Finance Reel Studio

FinReel is a local-first studio for generating **English personal-finance vertical videos (9:16 Reels / YouTube Shorts)** with deterministic financial math, local Kokoro narration, animated Remotion motion graphics, and a web-based preview & render queue.

## Key Features
- **Story & Math/SIP Script Generation (`src/script/`):**
  - Dual modes: **Story** (curiosity hooks + narrative beats) and **Math / SIP** (deterministic SIP, RD, FD, and EMI calculations via `src/script/finance.py`).
  - Strict compliance & accuracy validators (`src/script/validators.py`): Indian number grouping (`1,80,000`), respectful Telugu register, banned-phrase sanitization, and automatic LLM model fallback (`src/script/llm.py`).
- **Voice, SFX & Audio Mixing (`src/voice/`):**
  - Local Kokoro English voice (`am_adam`, Apache-2.0) with chunk caching, loudness mastering (`-14.0 LUFS`), synchronized SFX (`riser`, `whoosh`, `swipe`, `pop`), and optional background music (`None`, `Auto`, or manual track selection). No speech API key is required.
  - Automatic sound effects are generated locally; no SFX upload is required. Optional music is limited to tracks with license metadata listing YouTube, and recorded attribution is included in the output metadata. Metadata alone does not verify a license: review the actual terms before publishing.
- **Motion Graphics & Remotion Rendering (`video/src/`):**
  - **2D animated explainer** mode: portrait-free 9:16 scenes with animated characters, finance illustrations, transitions, English captions and local narration. A rule-based planner picks among illustrations for savings, debt, inflation, budgeting, income, investing, housing and other themes using the narration. It holds split visual beats from one sentence together and shows amounts only when present in the active caption. Illustrations are reusable, not custom-generated for every topic, and unsupported topics use a neutral discussion scene. Caption word timings are estimates and should be reviewed before publishing.
  - The specific ₹1,000 → ₹1,100 → ₹1,210 compound-interest example has a separately directed ten-scene sequence; it is selected only when its narration and figures match. Other scripts use the generic illustrated renderer.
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

Kokoro downloads its open model on the first narration run. After that one-time download, voice synthesis runs locally without an Azure account or API key.
Without an AI key, paste a complete English narration of at least 40 words; the studio splits your text into scenes locally and preserves its wording. A Gemini or Groq key is required to generate a script from a short idea. User-provided claims and calculations are not independently verified, so review them before publishing. The animated mode renders English captions and voice and currently supports 9:16 only. Select **2D animated explainer** in the studio; it does not require a portrait. Choose **Classic motion cards** to use the existing card and portrait options.

## Running FinReel Local Studio
```bash
python -m src.app.server
```
Then open **http://127.0.0.1:8000** in your browser.

FinReel is a local application, not a static GitHub Pages site: rendering requires a persistent Python process, FFmpeg, Node/Remotion, local model storage, and CPU resources. Pushing this repository to GitHub does not deploy a running application. The server binds to localhost by default; avoid exposing the local studio directly to the public internet.

## GitHub Actions cloud render

The **Cloud explainer render** workflow runs the portrait-free animated pipeline on a GitHub-hosted Linux runner. Once this workflow is on the default branch, open **Actions → Cloud explainer render → Run workflow**, paste a complete English narration of at least 40 words, and run it. Leave the input blank to use the emergency-fund sample. Download `finreel-cloud-render` from the completed run; it includes the video, narration, sync data and stage timings. Artifacts expire after seven days.

This is a batch render, not a hosted Studio interface. The workflow does not generate a story from a title. It uses local Kokoro narration and procedural sound effects without Azure or an LLM key. Model downloads and setup make the first run slower. Scripts and workflow results on a public repository may be visible to others; do not enter secrets or private material. Captions use estimated timings, and topic-based illustrated scenes may not match every sentence: review the video, audio, claims and licenses before publishing.

## Running Tests & Type Checks
```bash
# Python test suite
pytest -q

# Remotion TypeScript check
cd video
npx tsc --noEmit
```
