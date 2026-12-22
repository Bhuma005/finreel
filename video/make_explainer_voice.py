"""Generate the narration and original transition sounds for the sample."""
from pathlib import Path
import numpy as np
import soundfile as sf
import json
from src.voice.engine import KokoroEngine

OUT = Path('video/public')
OUT.mkdir(exist_ok=True)
engine = KokoroEngine(speed=1.08)
lines = [
    'Where does one hundred rupees a day really go?',
    'Imagine spending one hundred rupees every day on a snack or delivery.',
    'That is seven hundred rupees in one week. Small payments can be easy to miss.',
    'In a thirty day month, the same habit adds up to three thousand rupees.',
    'Now multiply one hundred by three hundred and sixty five days. The yearly total is thirty six thousand five hundred rupees.',
    'This is not investment growth. It is simply the total amount spent, with no interest or returns.',
    'If you reduce that expense by half, you save fifty rupees a day. That adds up to eighteen thousand two hundred and fifty rupees in one year.',
    'The takeaway: track your everyday spending, choose what matters, and decide where your money goes.',
]
parts = []
starts = []
cursor = 0.0
for i, line in enumerate(lines):
    path = OUT / f'explainer_line_{i}.wav'
    duration = engine.synthesize(line, path)
    audio, sr = sf.read(path, dtype='float32')
    starts.append(round(cursor, 3))
    pause = max(0.35, 4.0-duration) if i == 0 else 0.35
    parts.extend((audio, np.zeros(int(pause*sr), dtype=np.float32)))
    cursor += duration + pause
out = np.concatenate(parts)
for start in starts[1:]:
    n = int(.11 * 24000)
    t = np.arange(n) / 24000
    effect = .045 * np.sin(2 * np.pi * (520*t + 1700*t*t)) * np.exp(-35*t)
    offset = int(start * 24000)
    out[offset:offset+n] += effect.astype(np.float32)
sf.write(OUT / 'finance_explainer_voice.wav', out, 24000)
(Path('video/src') / 'finance_timing.json').write_text(json.dumps({'starts': starts, 'duration': len(out)/24000}), encoding='utf-8')
print(f'Saved {len(out)/24000:.1f} second narration and transition effects')
