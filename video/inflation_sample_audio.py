"""Produce sentence-timed voice and original effects for the animation test."""
import json
from pathlib import Path
import numpy as np
import soundfile as sf
from src.voice.engine import KokoroEngine

root = Path('video/public')
root.mkdir(parents=True, exist_ok=True)
engine = KokoroEngine(voice='am_adam', speed=1.02, max_sentences_per_chunk=1)
lines = [
    ('Why can the same one hundred rupees buy less next year?', 'Why can the same ₹100 buy less next year?'),
    ('Today, Ravi buys a basket of fruit for one hundred rupees.', 'Today, Ravi buys a basket of fruit for ₹100.'),
    ('Imagine its price rises ten percent over one year.', 'Imagine its price rises 10% over one year.'),
    ('The same basket now costs one hundred and ten rupees.', 'The same basket now costs ₹110.'),
]
rate = 24000
parts = []
cues = []
position = 0
for i, (spoken, caption) in enumerate(lines):
    path = root / f'inflation_test_line_{i}.wav'
    engine.synthesize(spoken, path)
    samples, sr = sf.read(path, dtype='float32')
    if sr != rate:
        raise ValueError('Unexpected sample rate')
    active = np.flatnonzero(np.abs(samples) > .003)
    if active.size:
        samples = samples[max(0, int(active[0]) - int(.04*sr)):min(len(samples), int(active[-1]) + int(.06*sr))]
    begin = position / sr
    parts.append(samples)
    position += len(samples)
    cues.append({'start':round(begin,3), 'end':round(position/sr,3), 'text':caption})
    pause = np.zeros(int(.23*sr),dtype=np.float32)
    parts.append(pause)
    position += len(pause)
samples = np.concatenate(parts)
for i, cue in enumerate(cues[1:]):
    offset = round(cue['start']*rate)
    t = np.arange(int(.14*rate))/rate
    fx = .025*np.sin(2*np.pi*((500+i*130)*t+900*t*t))*np.exp(-32*t)
    samples[offset:offset+len(fx)] += fx.astype(np.float32)
sf.write(root/'inflation_test_audio.wav',np.clip(samples,-1,1),rate)
(Path('video/src')/'inflation_test_timing.json').write_text(json.dumps({'cues':cues,'duration':round(len(samples)/rate,3)}),encoding='utf-8')
print(f'Animation test duration: {len(samples)/rate:.2f}s')
