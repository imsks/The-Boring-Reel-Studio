#!/usr/bin/env python3
"""Storyboard = the approval gate before a full render. Renders frames of the PLANNED edit (from edit.json, no video
render) every 3 s - the layout of edited/tech-talking-head.jpg - plus one settled frame per overlay, in about a minute.

  python3 tools/storyboard.py work/<proj> [--every 3] [--no-open]

Writes work/<proj>/storyboard.jpg, prints the overlay timeline and opens the sheet (macOS Preview). Show both to the
user and wait: "yes" -> python3 tools/render.py work/<proj> --name <name> --approved; changes -> edit plan.json /
captions.txt and run this again. render.py refuses full renders when the storyboard is older than the plan.
eval_* projects also keep each round (plan, captions, sheet, timeline) in work/<proj>/rounds/<n>/ for tools/eval.py.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_edit import label  # noqa: E402
from preview import render_sheet  # noqa: E402  (re-execs into .venv when Pillow is missing)

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('proj')
    ap.add_argument('--every', type=float, default=3.0)
    ap.add_argument('--no-open', action='store_true')
    a = ap.parse_args()
    proj = Path(a.proj).resolve()

    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_edit.py'), str(proj)], check=True)
    edit = json.loads((proj / 'edit.json').read_text())
    dur = edit['duration']
    overlays = [o for o in edit.get('overlays', []) if o['type'] != 'flash']
    marks = sorted({round(min(o['e'] - 0.05, o['s'] + min(0.8, (o['e'] - o['s']) / 2)), 2) for o in overlays})
    grid = [round(i * a.every + 0.5, 2) for i in range(int(dur / a.every) + 1) if i * a.every + 0.5 < dur]
    times = sorted(marks + [t for t in grid if all(abs(t - m) > a.every * 0.3 for m in marks)])

    out = proj / 'storyboard.jpg'
    w, h = render_sheet(str(proj / 'edit.json'), times, str(out), cols=8, scale=200 / edit.get('width', 1080),
                        label_color=(255, 230, 0), decimals=1)
    rel = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    lines = [f'storyboard: {rel} ({len(times)} frames, {w}x{h}) | {dur:.1f}s | {len(overlays)} overlays']
    lines += [f'  {o["s"]:6.1f}-{o["e"]:<6.1f} {label(o)}' for o in sorted(overlays, key=lambda o: o['s'])]
    print('\n'.join(lines))
    if proj.name.startswith('eval_'):  # tools/eval.py scores every round, not just the last one
        rnd = proj / 'rounds' / str(len(list(proj.glob('rounds/*'))) + 1)
        rnd.mkdir(parents=True)
        for f in ('plan.json', 'captions.txt', 'storyboard.jpg'):
            if (proj / f).exists():
                shutil.copy2(proj / f, rnd / f)
        (rnd / 'timeline.txt').write_text('\n'.join(lines) + '\n')
    print('-> show it to the user; full render only after they say yes (render.py --approved)')
    if sys.platform == 'darwin' and not a.no_open:
        subprocess.run(['open', str(out)], check=False)


if __name__ == '__main__':
    main()
