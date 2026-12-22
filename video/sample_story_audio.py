"""Generate sentence-timed local narration and original effects for the preview."""
import json
from pathlib import Path
import numpy as np
import soundfile as sf
from src.voice.engine import KokoroEngine

OUT = Path('video/public')
OUT.mkdir(parents=True, exist_ok=True)
engine = KokoroEngine(voice='am_adam', speed=1.0, max_sentences_per_chunk=1)
scenes = [
 [('Where does one hundred rupees a day really go? Let us follow the money.', 'Where does ₹100 a day really go? Let us follow the money.')],
 [('Meet Ravi.', 'Meet Ravi.'), ('Every afternoon, he spends one hundred rupees on a snack.', 'Every afternoon, he spends ₹100 on a snack.'), ('One payment feels small, so he hardly notices it.', 'One payment feels small, so he hardly notices it.')],
 [('But the habit repeats every day.', 'But the habit repeats every day.'), ('Seven payments add up to seven hundred rupees in just one week.', 'Seven payments add up to ₹700 in just one week.')],
 [('Now look at a thirty day month.', 'Now look at a 30-day month.'), ('One hundred rupees multiplied by thirty is three thousand rupees.', '₹100 multiplied by 30 is ₹3,000.'), ('That is spending, not investment growth.', 'That is spending, not investment growth.')],
 [('Across three hundred sixty five days, the total becomes thirty six thousand five hundred rupees.', 'Across 365 days, the total becomes ₹36,500.'), ('This is simply the amount spent, with no interest included.', 'This is simply the amount spent, with no interest included.')],
 [('What if Ravi cuts the daily expense in half?', 'What if Ravi cuts the daily expense in half?'), ('He still spends fifty rupees, and puts the other fifty into a savings jar.', 'He still spends ₹50, and puts the other ₹50 into a savings jar.')],
 [('Fifty rupees a day adds up to eighteen thousand two hundred fifty rupees over a year.', '₹50 a day adds up to ₹18,250 over a year.'), ('That assumes saving every day, without interest.', 'That assumes saving every day, without interest.')],
 [('The point is not to stop buying things you enjoy.', 'The point is not to stop buying things you enjoy.'), ('Track your spending, choose what matters, and decide where your money goes.', 'Track your spending, choose what matters, and decide where your money goes.')],
]
sr = 24000
parts = []
records = []
position = 0

def append_silence(seconds):
    global position
    silence = np.zeros(round(seconds * sr), dtype=np.float32)
    parts.append(silence)
    position += len(silence)

for idx, scene in enumerate(scenes):
    scene_start = position / sr
    cues = []
    for n, (spoken, caption) in enumerate(scene):
        path = OUT / f'educational_clip_{idx}_{n}.wav'
        engine.synthesize(spoken, path)
        audio, rate = sf.read(path, dtype='float32')
        if rate != sr:
            raise ValueError('Unexpected audio sample rate')
        active = np.flatnonzero(np.abs(audio) > .003)
        if len(active):
            start = max(0, int(active[0]) - round(.04 * sr))
            end = min(len(audio), int(active[-1]) + round(.07 * sr))
            audio = audio[start:end]
        cue_start = position / sr
        parts.append(audio)
        position += len(audio)
        cues.append({'start': round(cue_start, 3), 'end': round(position / sr, 3), 'text': caption})
        append_silence(.17 if n < len(scene)-1 else .25)
    if idx == 0 and position / sr < 4:
        append_silence(4-position/sr)
    records.append({'start': round(scene_start, 3), 'cues': cues})

audio = np.concatenate(parts)
for idx, record in enumerate(records[1:], 1):
    at = round(record['start'] * sr)
    count = int(.12 * sr)
    t = np.arange(count) / sr
    freq = [430, 670, 520, 780, 570, 720, 490][idx-1]
    tone = (.022*np.sin(2*np.pi*(freq*t + 1100*t*t))*np.exp(-36*t)).astype(np.float32)
    audio[at:at+count] += tone[:max(0, min(count, len(audio)-at))]
sf.write(OUT / 'educational_explainer_audio.wav', np.clip(audio, -1, 1), sr)
(Path('video/src') / 'educational_timing.json').write_text(json.dumps({'scenes': records, 'duration': round(len(audio)/sr, 3)}), encoding='utf-8')
print(f'Narration duration: {len(audio)/sr:.2f}s')
