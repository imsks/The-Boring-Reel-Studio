#!/usr/bin/env python3
"""Render QA stills of an edit at given times and tile them into one labeled sheet (no full render needed).

  python3 tools/preview.py work/<proj>/edit.json --times 0.5,3,8.2 -o work/<proj>/preview.jpg
  python3 tools/preview.py demo --every 2.5 -o work/demo_preview.jpg     # component gallery
"""
import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('edit', help='edit.json path or "demo"')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--times', default='')
    ap.add_argument('--every', type=float, default=0)
    ap.add_argument('--cols', type=int, default=6)
    ap.add_argument('--scale', type=float, default=0.3)
    a = ap.parse_args()

    if a.times:
        times = [float(x) for x in a.times.split(',')]
    else:
        if a.edit == 'demo':
            dur = json.loads((ROOT / 'renderer/src/demo-edit.json').read_text())['duration']
        else:
            dur = json.loads(Path(a.edit).read_text())['duration']
        step = a.every or 2.0
        times = [round(i * step + 0.4, 2) for i in range(int(dur / step) + 1) if i * step + 0.4 < dur]
    edit = a.edit if a.edit == 'demo' else str(Path(a.edit).resolve())
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(['node', 'scripts/stills.mjs', edit, td, ','.join(map(str, times)), '--scale', str(a.scale)],
                       cwd=ROOT / 'renderer', check=True, stdout=subprocess.DEVNULL)
        tiles = [(t, Image.open(Path(td) / f'{t:.2f}.jpg').convert('RGB')) for t in times]
        tw, th = tiles[0][1].size
        rows = (len(tiles) + a.cols - 1) // a.cols
        sheet = Image.new('RGB', (tw * a.cols, th * rows), (25, 25, 25))
        draw = ImageDraw.Draw(sheet)
        try:
            font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', max(14, tw // 12))
        except OSError:
            font = ImageFont.load_default()
        for i, (t, im) in enumerate(tiles):
            x, y = (i % a.cols) * tw, (i // a.cols) * th
            sheet.paste(im, (x, y))
            bx = draw.textbbox((0, 0), f'{t:.2f}s', font=font)
            draw.rectangle([x + 4, y + 4, x + 12 + bx[2], y + 10 + bx[3]], fill=(0, 0, 0))
            draw.text((x + 8, y + 6), f'{t:.2f}s', fill=(200, 247, 62), font=font)
        sheet.save(a.out, quality=88)
    print(f'wrote {a.out} ({len(times)} frames)')


if __name__ == '__main__':
    main()
