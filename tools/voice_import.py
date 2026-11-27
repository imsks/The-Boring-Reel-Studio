#!/usr/bin/env python3
"""Use the creator's own recorded voiceover (phone memo, mic, any audio/video file) for a reel.

  .venv/bin/python tools/voice_import.py ~/Downloads/vo.m4a --name <project> [--prompt "<Devanagari hint>"] [--train]

-> work/<project>/voice.wav (48 kHz mono, cleaned, -16 LUFS), audio16k.wav, words.json/words.txt (transcribe.py) and
voice.segments.json (sentence windows split at pauses, for tools/face_drive.py lip-sync). Then write captions.txt +
plan.json ("voice": "work/<project>/voice.wav"; with a lip-synced face as "source", or faceless).
--train also copies the clean take into assets/creator/<name>/rvc_dataset/ so the next tools/voice_train.sh run
learns from it (more real speech = a more natural cloned voice).
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sentences(words, pause=0.35, min_len=1.5, max_len=9.0):
    # max_len keeps every lip-sync chunk within MPS memory, so long run-on speech is cut at the next word
    segs, cur = [], []
    for i, w in enumerate(words):
        if cur:
            gap = w['s'] - cur[-1]['e']
            dur = cur[-1]['e'] - cur[0]['s']
            end_mark = cur[-1]['w'][-1:] in '.?!।'
            if (dur >= min_len and (gap >= pause or end_mark)) or dur >= max_len:
                segs.append(cur)
                cur = []
        cur.append(w)
    if cur:
        segs.append(cur)
    return [{'i': k, 'text': ' '.join(w['w'] for w in s), 's': s[0]['s'], 'e': s[-1]['e']} for k, s in enumerate(segs)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('--name', required=True, help='project folder under work/')
    ap.add_argument('--lang', default='hi')
    ap.add_argument('--prompt', default='', help='vocabulary hint for whisper (Devanagari for Hindi)')
    ap.add_argument('--voice', default='theboringfounder', help='creator name for --train')
    ap.add_argument('--train', action='store_true', help='add this take to the voice-model training set')
    a = ap.parse_args()

    src = Path(a.src).expanduser().resolve()
    out = ROOT / 'work' / a.name
    out.mkdir(parents=True, exist_ok=True)
    voice = out / 'voice.wav'
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(src), '-vn', '-af',
                    'highpass=f=70,afftdn=nf=-30,acompressor=threshold=0.125:ratio=2.5:attack=8:release=160:makeup=1.4,'
                    'loudnorm=I=-16:TP=-1.5:LRA=9', '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le', str(voice)], check=True)
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(voice), '-ar', '16000', '-ac', '1',
                    str(out / 'audio16k.wav')], check=True)
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'transcribe.py'), str(out / 'audio16k.wav'), '--lang', a.lang,
                    '--prompt', a.prompt, '--out', str(out)], check=True)
    segs = sentences(json.loads((out / 'words.json').read_text()))
    (out / 'voice.segments.json').write_text(json.dumps(segs, ensure_ascii=False, indent=1))
    print(f'work/{a.name}: voice.wav, words.txt, {len(segs)} sentences in voice.segments.json')
    if a.train:
        ds = ROOT / 'assets' / 'creator' / a.voice / 'rvc_dataset'
        ds.mkdir(parents=True, exist_ok=True)
        shutil.copy(voice, ds / f'{a.name}.wav')
        print(f'added to {ds.relative_to(ROOT)} - retrain: rm vendor/applio/logs/{a.voice}/filelist.txt && '
              f'tools/voice_train.sh {a.voice} 300')


if __name__ == '__main__':
    main()
