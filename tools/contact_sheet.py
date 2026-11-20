#!/usr/bin/env python3
"""Make a timestamped contact sheet (grid of frames) from a video for visual review.

Usage:
  python3 tools/contact_sheet.py VIDEO -o sheet.jpg [--every 2] [--times 1,2.5,9] [--cols 6] [--width 270]
  python3 tools/contact_sheet.py VIDEO -o sheet.jpg --start 10 --end 30 --every 1
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # fresh machine: system python3 has no Pillow -> rerun inside the project venv
    VENV_PY = Path(__file__).resolve().parent.parent / '.venv' / 'bin' / 'python'
    os.execv(VENV_PY, [str(VENV_PY), *sys.argv])


def duration(video):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', video],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)['format']['duration'])


def grab(video, t, width, dst):
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{t:.3f}', '-i', video,
                    '-frames:v', '1', '-vf', f'scale={width}:-2', '-q:v', '3', str(dst)], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('video')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--every', type=float, default=2.0)
    ap.add_argument('--times', default='')
    ap.add_argument('--start', type=float, default=0.0)
    ap.add_argument('--end', type=float, default=None)
    ap.add_argument('--cols', type=int, default=6)
    ap.add_argument('--width', type=int, default=270)
    a = ap.parse_args()

    dur = duration(a.video)
    if a.times:
        times = [float(x) for x in a.times.split(',') if x.strip()]
    else:
        end = min(a.end if a.end is not None else dur, dur - 0.05)
        times, t = [], a.start
        while t <= end:
            times.append(t)
            t += a.every
    if not times:
        sys.exit('no times')

    with tempfile.TemporaryDirectory() as td:
        tiles = []
        for i, t in enumerate(times):
            p = Path(td) / f'{i:04d}.jpg'
            grab(a.video, min(t, dur - 0.05), a.width, p)
            tiles.append((t, Image.open(p).convert('RGB')))
        tw, th = tiles[0][1].size
        rows = (len(tiles) + a.cols - 1) // a.cols
        sheet = Image.new('RGB', (tw * a.cols, th * rows), (20, 20, 20))
        draw = ImageDraw.Draw(sheet)
        try:
            font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', max(14, a.width // 12))
        except OSError:
            font = ImageFont.load_default()
        for i, (t, im) in enumerate(tiles):
            x, y = (i % a.cols) * tw, (i // a.cols) * th
            sheet.paste(im, (x, y))
            label = f'{t:.1f}s'
            bx = draw.textbbox((0, 0), label, font=font)
            draw.rectangle([x + 4, y + 4, x + 12 + bx[2], y + 10 + bx[3]], fill=(0, 0, 0))
            draw.text((x + 8, y + 6), label, fill=(255, 230, 0), font=font)
        sheet.save(a.out, quality=85)
        print(f'wrote {a.out} ({len(tiles)} frames, {sheet.size[0]}x{sheet.size[1]})')


if __name__ == '__main__':
    main()
