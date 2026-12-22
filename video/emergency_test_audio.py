import json
from pathlib import Path
import numpy as np
import soundfile as sf
from src.voice.engine import KokoroEngine

out = Path('video/public')
out.mkdir(parents=True, exist_ok=True)
lines = [
 ('Your scooter breaks down tomorrow. Could you pay for the repair?', 'Your scooter breaks down tomorrow. Could you pay for the repair?'),
 ('Meet Maya. She keeps some money aside for unexpected expenses.', 'Meet Maya. She keeps money aside for unexpected expenses.'),
 ('That money is called an emergency fund. Think of it as a safety cushion.', 'That money is called an emergency fund: a safety cushion.'),
 ('If she saves five hundred rupees each month, after six months she has three thousand rupees.', '₹500 each month × 6 months = ₹3,000.'),
 ('When the repair bill arrives, Maya can use her fund instead of borrowing.', 'When the repair bill arrives, Maya can use her fund instead of borrowing.'),
 ('Start with an amount you can afford, and build your cushion over time.', 'Start with an amount you can afford, and build your cushion over time.'),
]
rate=24000
engine=KokoroEngine(voice='am_adam', speed=0.97, max_sentences_per_chunk=1)
parts=[]; cues=[]; position=0
for i,(spoken,caption) in enumerate(lines):
    p=out / f'emergency_voice_{i}.wav'
    engine.synthesize(spoken,p)
    a,sr=sf.read(p,dtype='float32')
    assert sr==rate
    active=np.flatnonzero(np.abs(a)>.003)
    if len(active): a=a[max(0,active[0]-int(.06*sr)):min(len(a),active[-1]+int(.12*sr))]
    start=position/rate; parts.append(a); position+=len(a)
    cues.append(dict(start=round(start,3),end=round(position/rate,3),text=caption))
    pause=np.zeros(round((.32 if i<len(lines)-1 else .65)*rate),dtype='float32')
    parts.append(pause); position+=len(pause)
audio=np.concatenate(parts)
for index,cue in enumerate(cues[1:]):
    at=max(0,round(cue['start']*rate)-int(.16*rate)); t=np.arange(int(.12*rate))/rate
    freq=[460,620,520,720,580][index]
    tone=(.045*np.sin(2*np.pi*(freq*t+900*t*t))*np.exp(-28*t)).astype('float32')
    audio[at:at+len(tone)]+=tone
for scene,offset in [(1,2.5),(3,1.2),(4,2.2)]:
    at=round((cues[scene]['start']+offset)*rate)
    t=np.arange(int(.20*rate))/rate
    chime=(.025*(np.sin(2*np.pi*1050*t)+.5*np.sin(2*np.pi*1540*t))*np.exp(-18*t)).astype('float32')
    audio[at:at+len(chime)]+=chime
sf.write(out/'emergency_test_audio.wav',np.clip(audio,-1,1),rate)
Path('video/src/emergency_test_timing.json').write_text(json.dumps(dict(cues=cues,duration=round(len(audio)/rate,3))),encoding='utf-8')
print('Duration:',len(audio)/rate)
