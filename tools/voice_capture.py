#!/usr/bin/env python3
"""Capture the creator's voice from finished/raw videos into a reusable voice profile for cloned voiceovers.

  .venv/bin/python tools/voice_capture.py --name theboringfounder \
      --src ~/Downloads/raw.mp4:work/raw/words.json --src edited/tech-talking-head.mp4:work/refs/tech_words.json

Each --src is MEDIA[:WORDS_JSON]. WORDS_JSON (from tools/transcribe.py) makes clip picking speech-aware; without it
the tool transcribes the media itself. Output in assets/voice/<name>/:
  ref_01.wav ...   best 9-16 s clean clips (48 kHz mono, -20 LUFS) - short references
  ref_long.wav     ~45 s concatenation of the best clips - default reference for ZONOS3 (max 60 s)
  profile.json     clip list with sources, times, transcripts and scores
Re-running with more --src material improves the profile; existing clips are replaced.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
SR = 48000


def run(*a):
    subprocess.run(a, check=True)


def clean_audio(media, dst):
    # gentle: rumble cut + light leveling; no denoise (keeps the timbre natural for cloning)
    run('ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(media), '-vn', '-ac', '1', '-ar', str(SR),
        '-af', 'highpass=f=70,acompressor=threshold=0.1:ratio=2:attack=10:release=200', '-c:a', 'pcm_s16le', str(dst))


def transcribe(media, out_dir):
    wav = out_dir / 'a16k.wav'
    run('ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(media), '-vn', '-ac', '1', '-ar', '16000', str(wav))
    run(sys.executable, str(ROOT / 'tools' / 'transcribe.py'), str(wav), '--out', str(out_dir))
    return json.loads((out_dir / 'words.json').read_text())


def is_boundary(words, i):
    """True if a clip may end after words[i] (sentence punctuation or an audible pause)."""
    if i == len(words) - 1:
        return True
    return words[i]['w'][-1:] in '.,!?।' or words[i + 1]['s'] - words[i]['e'] >= 0.15


def windows(words, lo=9.0, hi=16.0):
    starts = [0] + [i + 1 for i in range(len(words) - 1) if is_boundary(words, i)]
    for i in starts:
        for j in range(i, len(words)):
            dur = words[j]['e'] - words[i]['s']
            if dur > hi:
                break
            if dur >= lo and is_boundary(words, j):
                yield words[i]['s'], words[j]['e'], words[i:j + 1]


def score(audio, s, e, ws):
    seg = audio[int(s * SR):int(e * SR)]
    if len(seg) < SR:
        return -1
    voiced = sum(w['e'] - w['s'] for w in ws) / (e - s)
    conf = float(np.mean([w.get('p', 0.5) for w in ws]))
    frames = seg[: len(seg) // 2400 * 2400].reshape(-1, 2400)
    rms = 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)
    active = rms[rms > rms.max() - 30]
    steadiness = 1.0 - min(1.0, float(np.std(active)) / 12.0)
    clip_pen = 0.3 if np.abs(seg).max() > 0.985 else 0.0
    return round(0.45 * voiced + 0.35 * conf + 0.2 * steadiness - clip_pen, 4)


def loudnorm(src, dst, lufs=-20):
    run('ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(src), '-af',
        f'loudnorm=I={lufs}:TP=-2:LRA=7,afade=t=in:d=0.03,areverse,afade=t=in:d=0.08,areverse',
        '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', str(dst))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', required=True)
    ap.add_argument('--src', action='append', required=True, help='MEDIA[:WORDS_JSON]')
    ap.add_argument('--clips', type=int, default=6)
    ap.add_argument('--long', type=float, default=45.0, help='seconds for ref_long.wav (<= 60)')
    a = ap.parse_args()

    out = ROOT / 'assets' / 'voice' / a.name
    out.mkdir(parents=True, exist_ok=True)
    cands = []
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        audios = []
        for k, spec in enumerate(a.src):
            media, _, wj = spec.partition(':')
            media = Path(media).expanduser()
            wav = td / f'src{k}.wav'
            clean_audio(media, wav)
            audio, _ = sf.read(str(wav), dtype='float32')
            words = json.loads(Path(wj).read_text()) if wj else transcribe(media, td)
            audios.append(audio)
            for s, e, ws in windows(words):
                s0, e0 = max(0, s - 0.12), min(len(audio) / SR, e + 0.18)
                cands.append({'src': str(media), 'k': k, 's': round(s0, 3), 'e': round(e0, 3),
                              'text': ' '.join(w['w'] for w in ws), 'score': score(audio, s0, e0, ws)})
        cands.sort(key=lambda c: -c['score'])
        picked = []
        for c in cands:
            if all(c['k'] != p['k'] or c['e'] <= p['s'] or c['s'] >= p['e'] for p in picked):
                picked.append(c)
            if len(picked) >= a.clips:
                break
        for old in out.glob('ref_*.wav'):
            old.unlink()
        long_parts, long_dur = [], 0.0
        gap = np.zeros(int(0.35 * SR), dtype=np.float32)
        for n, c in enumerate(picked, 1):
            seg = audios[c['k']][int(c['s'] * SR):int(c['e'] * SR)]
            raw = td / f'clip{n}.wav'
            sf.write(str(raw), seg, SR)
            c['file'] = f'ref_{n:02d}.wav'
            loudnorm(raw, out / c['file'])
            if long_dur + (c['e'] - c['s']) <= min(a.long, 59.0):
                long_parts += [seg, gap]
                long_dur += c['e'] - c['s'] + 0.35
        raw = td / 'long.wav'
        sf.write(str(raw), np.concatenate(long_parts[:-1]), SR)
        loudnorm(raw, out / 'ref_long.wav')
    profile = {'name': a.name, 'default_reference': 'ref_long.wav', 'language': 'hi',
               'note': 'Creator voice for local ZONOS3 cloning. Private: never upload to third-party services.',
               'long_seconds': round(long_dur - 0.35, 2), 'clips': picked}
    (out / 'profile.json').write_text(json.dumps(profile, ensure_ascii=False, indent=1))
    print(f'{len(picked)} clips + ref_long.wav ({long_dur - 0.35:.1f}s) -> {out}')
    for c in picked:
        print(f"  {c['file']} score={c['score']} {c['e'] - c['s']:.1f}s  {Path(c['src']).name}@{c['s']:.1f}")


if __name__ == '__main__':
    main()
