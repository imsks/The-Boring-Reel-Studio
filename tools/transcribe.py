#!/usr/bin/env python3
"""Word-level transcription with mlx-whisper (Apple Silicon GPU), robust for Hinglish.

  .venv/bin/python tools/transcribe.py work/<proj>/audio16k.wav --lang hi --prompt "तीस लाख, DSA, Vercel"

Audio is split at silences into <= --chunk second pieces before decoding: whisper's 30 s windows
truncate or *translate* code-mixed speech, short chunks don't. Use a Devanagari prompt for Hindi
(a Latin-script prompt nudges the model into English translation).

Writes next to the audio:
  words.json  [{"i":0,"w":"तीस","s":0.12,"e":0.40,"p":0.93}, ...]   (seconds on the edit timeline)
  words.txt   one line per chunk: "[i0-i1] s-e | word(i) word(i) ..."  <- read this to write captions.txt
"""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault('HF_HOME', str(ROOT / 'assets' / 'models' / 'hf'))

import mlx_whisper  # noqa: E402
import numpy as np  # noqa: E402

MODEL = 'mlx-community/whisper-large-v3-turbo'
SR = 16000


def load_16k(path):
    raw = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', path, '-ac', '1', '-ar', str(SR),
                          '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def silences(path, noise_db=-32, min_d=0.25):
    err = subprocess.run(['ffmpeg', '-hide_banner', '-i', path, '-af', f'silencedetect=noise={noise_db}dB:d={min_d}',
                          '-f', 'null', '-'], capture_output=True, text=True).stderr
    st = [float(x) for x in re.findall(r'silence_start: ([\d.]+)', err)]
    en = [float(x) for x in re.findall(r'silence_end: ([\d.]+)', err)]
    return list(zip(st, en))


def plan_chunks(total, sils, max_len):
    cuts, start = [], 0.0
    mids = [(a + b) / 2 for a, b in sils if a > 0.5 and b < total - 0.5]
    while total - start > max_len:
        cands = [m for m in mids if start + 3 < m <= start + max_len]
        cut = max(cands) if cands else start + max_len
        cuts.append((start, cut))
        start = cut
    cuts.append((start, total))
    return cuts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('audio')
    ap.add_argument('--lang', default='hi', help='hi for Hindi/Hinglish (Devanagari+English output), en for English')
    ap.add_argument('--prompt', default='', help='vocabulary hint in the spoken script (Devanagari for hi)')
    ap.add_argument('--model', default=MODEL)
    ap.add_argument('--chunk', type=float, default=12.0, help='max seconds per decoded chunk')
    ap.add_argument('--out', default=None, help='output dir (default: audio dir)')
    a = ap.parse_args()

    out = Path(a.out or Path(a.audio).parent)
    audio = load_16k(a.audio)
    total = len(audio) / SR
    chunks = plan_chunks(total, silences(a.audio), a.chunk)
    words, lines = [], []
    for c0, c1 in chunks:
        piece = audio[int(c0 * SR):int(c1 * SR)]
        res = mlx_whisper.transcribe(
            piece, path_or_hf_repo=a.model, language=a.lang, word_timestamps=True,
            initial_prompt=a.prompt or None, condition_on_previous_text=False, temperature=(0.0, 0.2, 0.4),
        )
        i0 = len(words)
        for seg in res['segments']:
            for w in seg.get('words', []):
                txt = w['word'].strip()
                if txt:
                    words.append({'i': len(words), 'w': txt, 's': round(c0 + w['start'], 3),
                                  'e': round(c0 + w['end'], 3), 'p': round(w.get('probability', 0), 3)})
        if len(words) > i0:
            seg_words = ' '.join(f"{x['w']}({x['i']})" for x in words[i0:])
            lines.append(f"[{i0}-{len(words) - 1}] {words[i0]['s']:.2f}-{words[-1]['e']:.2f} | {seg_words}")
        print(f'chunk {c0:6.2f}-{c1:6.2f}s: {len(words) - i0} words', flush=True)
    (out / 'words.json').write_text(json.dumps(words, ensure_ascii=False, indent=0))
    (out / 'words.txt').write_text('\n'.join(lines) + '\n')
    print(f'{len(words)} words in {len(chunks)} chunks ({total:.1f}s) -> {out}/words.json, words.txt')


if __name__ == '__main__':
    main()
