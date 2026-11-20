#!/usr/bin/env python3
"""Publish a finished reel as a git-tracked example (render.py runs this after every full render).

  python3 tools/publish.py <name> --project work/<proj> [--crf 23]

output/<name>.mp4 -> examples/<name>.mp4 (compact H.264, ~3x smaller than the CRF-16 master; copied as-is when it
is already small), examples/<name>.jpg (contact sheet) and a row in examples/README.md (style, length, tokens from
logs/token_usage.csv, plan link). The full-quality master stays in output/ (not in git).
"""
import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EX = ROOT / 'examples'
INDEX = EX / 'README.md'
HEADER = """# Examples

Finished reels made with this pipeline: compact H.264 copies (the full-quality masters stay in `output/`, untracked).
Each has a contact sheet (`<name>.jpg`), its plan in `work/<project>/` and its token cost in
[logs/token_usage.csv](../logs/token_usage.csv). `tools/render.py` adds/updates a row after every full render.

| reel | style | length | tokens | plan |
|---|---|---|---|---|
"""
THEME_STYLE = {'tech': 'tech-talking-head', 'aipm': 'aipm-faceless'}


def probe(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,bit_rate', '-of', 'json', str(path)],
                         capture_output=True, text=True, check=True).stdout
    f = json.loads(out)['format']
    return float(f['duration']), int(f.get('bit_rate') or 0)


def compact(src, dst, crf=23, width=None):
    """Small H.264 copy of a master (copied as-is when it is already <= 4 Mbps); -> duration in seconds."""
    dur, rate = probe(src)
    if rate and rate <= 4_000_000 and not width:
        dst.write_bytes(src.read_bytes())
    else:
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(src), '-c:v', 'libx264',
                        *(['-vf', f'scale={width}:-2'] if width else []),
                        '-preset', 'slow', '-crf', str(crf), '-pix_fmt', 'yuv420p', '-colorspace', 'bt709',
                        '-color_primaries', 'bt709', '-color_trc', 'bt709', '-c:a', 'aac', '-b:a', '160k',
                        '-movflags', '+faststart', str(dst)], check=True)
    return dur


def tokens_for(name):
    log = ROOT / 'logs' / 'token_usage.csv'
    rows = [r for r in csv.DictReader(log.open()) if r['video'] == name] if log.exists() else []
    n = int(rows[-1]['total_tokens'] or 0) if rows else 0
    return f'{n / 1e6:.1f}M' if n >= 1e6 else f'{n / 1e3:.0f}k' if n else '-'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--project', required=True)
    ap.add_argument('--crf', type=int, default=23)
    a = ap.parse_args()
    src, proj = ROOT / 'output' / f'{a.name}.mp4', Path(a.project).resolve()
    if not src.exists():
        sys.exit(f'no output/{a.name}.mp4')
    EX.mkdir(exist_ok=True)
    dst, sheet = EX / f'{a.name}.mp4', EX / f'{a.name}.jpg'
    dur = compact(src, dst, a.crf)
    if not sheet.exists() or sheet.stat().st_mtime < src.stat().st_mtime:
        subprocess.run([sys.executable, str(ROOT / 'tools' / 'contact_sheet.py'), str(dst), '-o', str(sheet),
                        '--every', '3', '--cols', '8', '--width', '200'], check=True, stdout=subprocess.DEVNULL)

    plan = json.loads((proj / 'plan.json').read_text()) if (proj / 'plan.json').exists() else {}
    style = plan.get('preset') or THEME_STYLE.get(plan.get('theme'), plan.get('theme', '-'))
    row = (f'| [{a.name}.mp4]({a.name}.mp4) · [sheet]({a.name}.jpg) | {style} | {dur:.0f} s | {tokens_for(a.name)} | '
           f'[work/{proj.name}](../work/{proj.name}/plan.json) |\n')
    text = INDEX.read_text() if INDEX.exists() else HEADER
    pattern = re.compile(rf'^\| \[{re.escape(a.name)}\.mp4\].*\n', re.M)
    text = pattern.sub(lambda _: row, text) if pattern.search(text) else text + row
    INDEX.write_text(text)
    print(f'example: examples/{a.name}.mp4 ({dst.stat().st_size / 1e6:.1f} MB, master {src.stat().st_size / 1e6:.0f} MB)'
          f' + {sheet.name}')


if __name__ == '__main__':
    main()
