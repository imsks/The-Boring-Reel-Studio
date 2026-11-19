#!/usr/bin/env python3
"""Word timings for a generated voiceover whose script we already know (faceless reels).

  .venv/bin/python tools/align_vo.py work/<proj>/voice.wav        # needs voice.segments.json from voiceover.py

Words always come from the script (exact text); only the timing comes from whisper. Each line is decoded on its own
slice WITHOUT a prompt (a prompt containing the line makes whisper skip those words). If the decoded word count
matches the script line, timings map 1:1; otherwise script words are spread over the line's speech span by character
weight. Writes words.json + words.txt next to the wav (same format as tools/transcribe.py).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('HF_HOME', str(ROOT / 'assets' / 'models' / 'hf'))

import mlx_whisper  # noqa: E402
import numpy as np  # noqa: E402

SR = 16000


def load_16k(path):
    raw = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', str(path), '-ac', '1', '-ar', str(SR),
                          '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def align(wav, lang='hi'):
    wav = Path(wav)
    segs = json.loads(wav.with_suffix('.segments.json').read_text())
    audio = load_16k(wav)
    words, lines = [], []
    for seg in segs:
        s, e = seg['s'], seg['e']
        script = seg['text'].split()
        piece = audio[int(s * SR):int(e * SR) + int(0.1 * SR)]
        res = mlx_whisper.transcribe(piece, path_or_hf_repo='mlx-community/whisper-large-v3-turbo', language=lang,
                                     word_timestamps=True, condition_on_previous_text=False)
        asr = [w for sg in res['segments'] for w in sg.get('words', []) if w['word'].strip()]
        if len(asr) == len(script):
            times = [(s + w['start'], min(e, s + w['end'])) for w in asr]
            how = '1:1'
        else:
            a0 = s + (asr[0]['start'] if asr else 0.0)
            a1 = min(e, s + asr[-1]['end']) if asr else e
            weights = [max(2, len(x)) for x in script]
            tot, acc, times = sum(weights), a0, []
            for wt in weights:
                d = (a1 - a0) * wt / tot
                times.append((acc, acc + d))
                acc += d
            how = f'spread ({len(asr)} asr vs {len(script)} script words)'
        i0 = len(words)
        for txt, (ws, we) in zip(script, times):
            words.append({'i': len(words), 'w': txt, 's': round(ws, 3), 'e': round(we, 3)})
        lines.append(f"[{i0}-{len(words) - 1}] {words[i0]['s']:.2f}-{words[-1]['e']:.2f} | "
                     + ' '.join(f"{x['w']}({x['i']})" for x in words[i0:]) + f'    # timing: {how}')
    (wav.parent / 'words.json').write_text(json.dumps(words, ensure_ascii=False, indent=0))
    (wav.parent / 'words.txt').write_text('\n'.join(lines) + '\n')
    return words


if __name__ == '__main__':
    w = align(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'hi')
    print(f'{len(w)} words -> {Path(sys.argv[1]).parent}/words.json, words.txt')
