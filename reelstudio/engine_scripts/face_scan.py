#!/usr/bin/env python3
"""Runs inside the LatentSync venv (cwd vendor/latentsync): index clean talking-face stretches for lip-sync.

  python face_scan.py --root <studio> --vocals <dir with htdemucs/<id>/vocals.wav> --out face_library.json a.mp4 ...

A frame (25 fps scan) is usable when InsightFace finds exactly one confident face (hands over the mouth drop the
score). Consecutive usable frames with a steady face box (no zoom cut / jump; <= 4-frame detection gaps bridged)
form a segment; segments >= --min seconds are kept with the median face box and the speech energy of that stretch
(vocals RMS), so per-sentence driving clips can be picked by length and energy.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2  # noqa: F401  (insightface needs it importable)
import numpy as np
import soundfile as sf

sys.path.insert(0, '.')
from latentsync.utils.face_detector import FaceDetector  # noqa: E402

FPS = 25


def frames(path):
    w, h = map(int, subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v', '-show_entries',
                                    'stream=width,height', '-of', 'csv=p=0', str(path)],
                                   capture_output=True, text=True, check=True).stdout.strip().split(','))
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', str(path), '-vf', f'fps={FPS}', '-f', 'rawvideo',
                          '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE)
    while True:
        buf = p.stdout.read(w * h * 3)
        if len(buf) < w * h * 3:
            break
        yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)


def scan(path, det, min_score):
    rows = []
    for fr in frames(path):
        faces = [f for f in det.app.get(fr) if f.det_score > min_score]
        rows.append(faces[0].bbox.tolist() if len(faces) == 1 else None)
    return rows


def jump(p, b):
    # punch-in zooms (~10%) are fine for lip-sync; split only on real cuts / reframes
    pw, bw = p[2] - p[0], b[2] - b[0]
    return abs((b[0] + b[2]) - (p[0] + p[2])) / 2 > 0.3 * pw or abs(bw / pw - 1) > 0.3


def segments(rows, min_len, max_gap=4):
    out, cur, gap = [], [], 0
    for i, b in enumerate(rows + [None] * (max_gap + 1)):
        if b is None and cur and gap < max_gap:
            gap += 1
            continue
        if cur and (b is None or jump(rows[cur[-1]], b)):
            if len(cur) >= min_len * FPS:
                out.append(list(range(cur[0], cur[-1] + 1)))
            cur = []
        gap = 0
        if b is not None:
            cur.append(i)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('videos', nargs='+')
    ap.add_argument('--root', required=True)
    ap.add_argument('--vocals', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--min', type=float, default=1.5, help='shortest segment kept (s)')
    ap.add_argument('--score', type=float, default=0.8, help='minimum face detection score')
    a = ap.parse_args()
    root, vocals = Path(a.root), Path(a.vocals)
    det = FaceDetector(device='cpu')
    lib = []
    for vid in sorted(Path(v).resolve() for v in a.videos):
        rows = scan(vid, det, a.score)
        voc = vocals / 'htdemucs' / vid.stem / 'vocals.wav'
        audio, sr = sf.read(str(voc), dtype='float32') if voc.exists() else (None, 0)
        if audio is not None and audio.ndim > 1:
            audio = audio.mean(axis=1)
        segs = segments(rows, a.min)
        for idx in segs:
            s, e = idx[0] / FPS, (idx[-1] + 1) / FPS
            box = np.median(np.array([rows[i] for i in idx if rows[i] is not None]), axis=0).round().astype(int).tolist()
            rms = float(np.sqrt(np.mean(audio[int(s * sr):int(e * sr)] ** 2))) if audio is not None else 0.0
            lib.append({'src': str(vid.relative_to(root)), 's': round(s, 2), 'e': round(e, 2),
                        'dur': round(e - s, 2), 'box': box, 'rms': round(rms, 4)})
        good = sum(r is not None for r in rows)
        print(f'{vid.name}: {good}/{len(rows)} usable frames, {len(segs)} segments, '
              f'{sum(len(i) for i in segs) / FPS:.1f}s', flush=True)
    Path(a.out).write_text(json.dumps(lib, indent=1))
    print(f'{len(lib)} segments, {sum(x["dur"] for x in lib):.1f}s -> {a.out}')


if __name__ == '__main__':
    main()
