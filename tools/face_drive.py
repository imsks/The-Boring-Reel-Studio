#!/usr/bin/env python3
"""Build per-sentence lip-sync driving clips from the face library (tools/face_library.py).

  .venv/bin/python tools/face_drive.py work/<p> [--name theboringfounder] [--size 768x752]

For each sentence window of work/<p>/voice.segments.json (sentence start -> next sentence start; the last one runs to
the end of voice.wav) it picks clean face segments (louder lines get livelier footage, each segment used once while
possible), crops them to one framing (face centred, eye line at 40%) and writes work/<p>/drive/NN.mp4 (25 fps, no
audio, exact frame count) + NN.wav (16 kHz voice) + drive/sheet.jpg (first frame of each clip).
Then lip-sync each pair with LatentSync and join the results: tools/face_lipsync.sh work/<p>.
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
FPS = 25
SRC_W, SRC_H = 720, 1280


def run(*a):
    subprocess.run(a, check=True)


def crop_for(box, aspect, zoom, eye_at):
    x1, y1, x2, y2 = box
    w = min(zoom * (x2 - x1), SRC_W)
    h = min(w / aspect, SRC_H)
    w = h * aspect
    cx, eye = (x1 + x2) / 2, y1 + 0.4 * (y2 - y1)
    left = min(max(cx - w / 2, 0), SRC_W - w)
    top = min(max(eye - eye_at * h, 0), SRC_H - h)
    return [int(round(v / 2) * 2) for v in (w, h, left, top)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('project')
    ap.add_argument('--name', default='theboringfounder')
    ap.add_argument('--size', default='768x752', help='driving clip size (matches the 1080x1056 split panel aspect)')
    ap.add_argument('--zoom', type=float, default=1.6, help='crop width / face width (tight keeps burned-in text out)')
    ap.add_argument('--eye', type=float, default=0.4, help='eye line height in the crop (higher = less chin/chest)')
    ap.add_argument('--only', help='use segments of this source reel only (one outfit/room for the whole reel)')
    ap.add_argument('--exclude', nargs='*', default=[], help='segments to skip, as <reel>@<start s> (e.g. Dejlz-mRK9v@7.0)')
    a = ap.parse_args()
    proj = Path(a.project)
    out_w, out_h = map(int, a.size.split('x'))
    lib = json.loads((ROOT / 'assets' / 'creator' / a.name / 'face_library.json').read_text())
    if a.only:
        lib = [x for x in lib if Path(x['src']).stem == a.only]
    lib = [x for x in lib if f"{Path(x['src']).stem}@{x['s']:.1f}" not in a.exclude]
    segs = json.loads((proj / 'voice.segments.json').read_text())
    voice, sr = sf.read(str(proj / 'voice.wav'), dtype='float32')
    total = len(voice) / sr
    starts = [0.0] + [s['s'] for s in segs[1:]]
    ends = starts[1:] + [total]
    frames = [round(e * FPS) - round(s * FPS) for s, e in zip(starts, ends)]
    line_rms = [float(np.sqrt(np.mean(voice[int(s['s'] * sr):int(s['e'] * sr)] ** 2))) for s in segs]

    # liveliest footage for the loudest lines; long segments are consumed piece by piece so footage isn't repeated
    pool = sorted(lib, key=lambda x: -x['rms'])
    left_f = [int(c['dur'] * FPS) for c in pool]
    off_f = [0] * len(pool)
    order = sorted(range(len(segs)), key=lambda i: -line_rms[i])
    plan = {}
    for i in order:
        need, parts = frames[i], []
        while need > 0:
            if max(left_f) <= 0:  # out of fresh footage: start reusing
                left_f = [int(c['dur'] * FPS) for c in pool]
                off_f = [0] * len(pool)
            fit = [j for j in range(len(pool)) if left_f[j] >= need]
            j = fit[0] if fit else max(range(len(pool)), key=lambda j: left_f[j])
            take = min(need, left_f[j])
            c = dict(pool[j], s=round(pool[j]['s'] + off_f[j] / FPS, 2))
            parts.append((c, take))
            off_f[j] += take
            left_f[j] -= take
            need -= take
        plan[i] = parts

    drive = proj / 'drive'
    drive.mkdir(exist_ok=True)
    aspect = out_w / out_h
    for i in range(len(segs)):
        pieces = []
        for k, (c, n) in enumerate(plan[i]):
            w, h, left, top = crop_for(c['box'], aspect, a.zoom, a.eye)
            piece = drive / f'.{i:02d}_{k}.mp4'
            run('ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', str(c['s']), '-i', str(ROOT / c['src']),
                '-an', '-vf', f'fps={FPS},crop={w}:{h}:{left}:{top},scale={out_w}:{out_h}:flags=lanczos',
                '-frames:v', str(n), '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', str(piece))
            pieces.append(piece)
        lst = drive / f'.{i:02d}.txt'
        lst.write_text(''.join(f"file '{p.name}'\n" for p in pieces))
        run('ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst),
            '-frames:v', str(frames[i]), '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', str(drive / f'{i:02d}.mp4'))
        for p in pieces:
            p.unlink()
        lst.unlink()
        run('ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{starts[i]:.3f}', '-t',
            f'{frames[i] / FPS:.3f}', '-i', str(proj / 'voice.wav'), '-ac', '1', '-ar', '16000', str(drive / f'{i:02d}.wav'))
        print(f'{i:02d}: {frames[i] / FPS:5.2f}s <- ' + ' + '.join(f"{Path(c['src']).stem}@{c['s']:.1f}" for c, _ in plan[i]))
    clips = sorted(drive.glob('[0-9][0-9].mp4'))
    run('ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *sum([['-i', str(c)] for c in clips], []),
        '-filter_complex', ''.join(f'[{k}:v]trim=end_frame=1,scale=200:-2[v{k}];' for k in range(len(clips)))
        + ''.join(f'[v{k}]' for k in range(len(clips))) + f'hstack={len(clips)}', '-frames:v', '1',
        str(drive / 'sheet.jpg'))
    (drive / 'frames.json').write_text(json.dumps(frames))
    print(f'{len(clips)} driving clips, {sum(frames) / FPS:.2f}s -> {drive}')


if __name__ == '__main__':
    main()
