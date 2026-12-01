"""Human-in-the-loop 'Pick Backgrounds' local web UI for building assets/backgrounds/ from Pixabay."""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from src.vision.bg_library import BG_THEMES, load_background_library, save_to_background_library
from src.vision.pixabay import PixabayCandidate, search_pixabay_photos


def _render_html() -> str:
    themes_json = json.dumps(list(BG_THEMES))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>FinReel — Pick Backgrounds (Pixabay Human-in-the-Loop)</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #14151b; color: #f7f5f0; margin: 0; padding: 24px; }}
  h1 {{ margin: 0 0 8px; font-size: 24px; }}
  p.sub {{ color: #a8adb8; margin: 0 0 20px; }}
  .themes {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 20px; }}
  .theme-btn {{ background: #232530; color: #f7f5f0; border: 1px solid #383b4a; padding: 10px 14px; border-radius: 999px; cursor: pointer; font-weight: 600; }}
  .theme-btn.active {{ background: #e85d3f; border-color: #e85d3f; color: #fff; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }}
  .card {{ background: #1c1e27; border: 1px solid #2e3140; border-radius: 16px; overflow: hidden; display: flex; flex-direction: column; }}
  .card img {{ width: 100%; height: 220px; object-fit: cover; background: #0d0e12; }}
  .card-body {{ padding: 14px; display: flex; flex-direction: column; gap: 8px; flex: 1; }}
  .credit {{ font-size: 13px; color: #cbd0da; }}
  .credit a {{ color: #7db4ff; text-decoration: none; }}
  .dims {{ font-size: 12px; color: #9ba1ae; }}
  .actions {{ display: flex; gap: 8px; margin-top: auto; }}
  button.save {{ flex: 1; background: #1f8b4c; color: #fff; border: 0; padding: 10px; border-radius: 10px; font-weight: 700; cursor: pointer; }}
  button.reject {{ background: #3b2428; color: #ffb3b3; border: 1px solid #6b353c; padding: 10px 12px; border-radius: 10px; font-weight: 600; cursor: pointer; }}
  .status {{ margin: 12px 0; padding: 10px 14px; border-radius: 10px; background: #20232e; color: #e2e5ec; min-height: 20px; }}
  .lib {{ margin-top: 32px; border-top: 1px solid #2c2f3c; padding-top: 20px; }}
</style>
</head>
<body>
  <h1>Pick Backgrounds (Human-in-the-Loop Pixabay)</h1>
  <p class="sub">Click a theme or search any topic to view top 5 Pixabay candidates. Images are saved to <code>assets/backgrounds/</code> only when you click <strong>Save to Library</strong>.</p>
  <div style="display:flex;gap:8px;margin-bottom:14px;max-width:520px;">
    <input id="customQuery" type="text" placeholder="Search any topic (e.g. sports car, coffee, iphone)..." style="flex:1;padding:10px 12px;border-radius:10px;border:1px solid #383b4a;background:#1c1e27;color:#f7f5f0;" />
    <button class="theme-btn active" onclick="const q=document.getElementById('customQuery').value.trim(); if(q) loadTheme(q);">Search</button>
  </div>
  <div class="themes" id="themes"></div>
  <div class="status" id="status">Select a theme above to load top 5 Pixabay results.</div>
  <div class="grid" id="grid"></div>
  <div class="lib">
    <h2 id="libTitle">Saved Library (0)</h2>
    <div class="grid" id="libGrid"></div>
  </div>
<script>
const THEMES = {themes_json};
let activeTheme = THEMES[0];
const rejected = new Set();

function renderThemes() {{
  const el = document.getElementById('themes');
  el.innerHTML = THEMES.map(t => `<button class="theme-btn ${{t===activeTheme?'active':''}}" onclick="loadTheme('${{t}}')">${{t}}</button>`).join('');
}}

async function loadTheme(theme) {{
  activeTheme = theme;
  renderThemes();
  document.getElementById('status').textContent = `Searching Pixabay (cached 24h) for "${{theme}}"...`;
  const res = await fetch(`/api/search?theme=${{encodeURIComponent(theme)}}`);
  const data = await res.json();
  if (!res.ok) {{
    document.getElementById('status').textContent = data.error || 'Search failed.';
    document.getElementById('grid').innerHTML = '';
    return;
  }}
  document.getElementById('status').textContent = `Showing ${{data.candidates.length}} Pixabay results for "${{theme}}". Click Save to Library or Reject.`;
  renderCandidates(data.candidates);
}}

function renderCandidates(cands) {{
  const grid = document.getElementById('grid');
  grid.innerHTML = cands.filter(c => !rejected.has(c.id)).map(c => `
    <div class="card" id="cand-${{c.id}}">
      <img src="${{c.preview_url}}" alt="${{c.tags}}" />
      <div class="card-body">
        <div class="dims">ID: ${{c.id}} • Reported: ${{c.width}}×${{c.height}}</div>
        <div class="credit">Image by <strong>${{c.user}}</strong> on <a href="${{c.page_url}}" target="_blank" rel="noopener">Pixabay ↗</a></div>
        <div class="actions">
          <button class="save" onclick='saveCand(${{JSON.stringify(c)}})'>Save to Library</button>
          <button class="reject" onclick="rejectCand(${{c.id}})">Reject</button>
        </div>
      </div>
    </div>
  `).join('');
}}

async function saveCand(cand) {{
  document.getElementById('status').textContent = `Saving Pixabay #${{cand.id}} into assets/backgrounds/...`;
  const res = await fetch('/api/save', {{
    method: 'POST',
    headers: {{'Content-Type': 'application/json'}},
    body: JSON.stringify({{ candidate: cand, theme: activeTheme }})
  }});
  const data = await res.json();
  if (!res.ok) {{
    document.getElementById('status').textContent = `Rejected: ${{data.error}}`;
    return;
  }}
  document.getElementById('status').textContent = `Saved ${{data.file}} (${{data.width}}×${{data.height}}) with license.json!`;
  refreshLibrary();
}}

function rejectCand(id) {{
  rejected.add(id);
  const el = document.getElementById('cand-' + id);
  if (el) el.remove();
}}

async function refreshLibrary() {{
  const res = await fetch('/api/library');
  const data = await res.json();
  document.getElementById('libTitle').textContent = `Saved Library (${{data.entries.length}})`;
  document.getElementById('libGrid').innerHTML = data.entries.map(e => `
    <div class="card">
      <img src="/assets/backgrounds/${{e.file}}" />
      <div class="card-body">
        <div class="dims">${{e.provider}} #${{e.image_id}} • ${{e.width}}×${{e.height}}</div>
        <div class="credit">By <strong>${{e.photographer}}</strong> • <a href="${{e.page_url}}" target="_blank">Link ↗</a></div>
        <div class="dims">${{e.theme_tags.slice(0, 4).join(', ')}}</div>
      </div>
    </div>
  `).join('');
}}

renderThemes();
refreshLibrary();
</script>
</body>
</html>"""


class PickerHandler(BaseHTTPRequestHandler):
    library_dir: Path = Path("assets/backgrounds")

    def _send_json(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            html = _render_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return

        if parsed.path == "/api/search":
            qs = parse_qs(parsed.query)
            theme = (qs.get("theme") or [BG_THEMES[0]])[0]
            try:
                cands = search_pixabay_photos(theme, per_page=5, orientation="all")
                self._send_json(200, {"theme": theme, "candidates": [asdict(c) for c in cands]})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})
            return

        if parsed.path == "/api/library":
            entries = load_background_library(self.library_dir)
            self._send_json(
                200,
                {
                    "entries": [
                        {
                            "file": e.image_path.name,
                            "provider": e.provider,
                            "image_id": e.image_id,
                            "page_url": e.page_url,
                            "photographer": e.photographer,
                            "width": e.width,
                            "height": e.height,
                            "theme_tags": e.theme_tags,
                        }
                        for e in entries
                    ]
                },
            )
            return

        if parsed.path.startswith("/assets/backgrounds/"):
            fname = Path(parsed.path).name
            fp = self.library_dir / fname
            if fp.is_file() and fp.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                data = fp.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

        self.send_error(404)

    def do_POST(self) -> None:
        if self.path != "/api/save":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        c_dict = body["candidate"]
        theme = str(body.get("theme", BG_THEMES[0]))
        cand = PixabayCandidate(**c_dict)
        try:
            img_p, _ = save_to_background_library(cand, theme_tag=theme, library_dir=self.library_dir)
            from PIL import Image
            with Image.open(img_p) as im:
                w, h = im.size
            self._send_json(200, {"file": img_p.name, "width": w, "height": h})
        except Exception as exc:
            self._send_json(400, {"error": str(exc)})


def main() -> None:
    port = int(os.environ.get("FINREEL_PICKER_PORT", "8765"))
    server = ThreadingHTTPServer(("127.0.0.1", port), PickerHandler)
    print(f"FinReel Background Picker running at http://127.0.0.1:{port} (Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
