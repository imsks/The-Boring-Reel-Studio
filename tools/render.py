#!/usr/bin/env python3
"""Render a project end-to-end: build edit.json -> audio mix -> Remotion video -> mux into output/.

  python3 tools/render.py work/<proj> --name <final_name> --approved   # full render, after the user OK'd storyboard.jpg
  python3 tools/render.py work/<proj> --frames 0-299     # partial test render -> work/<proj>/partial.mp4 (no approval)
  python3 tools/render.py work/<proj> --audio-only       # re-mix audio (music/sfx/voice changes) + re-mux, no video render

Outputs output/<name>.mp4 (with music bed when edit has "music") and output/<name>_nomusic.mp4
(use the no-music file when you'll add trending audio inside Instagram), then logs the tokens spent on the project
to logs/token_usage.csv (tools/tokens.py) and publishes examples/<name>.mp4 - except eval_* projects, which
tools/eval.py collects. Full renders need a storyboard (tools/storyboard.py) newer than
plan.json/captions.txt and --approved: the user must have said yes to it.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = str(ROOT / '.venv' / 'bin' / 'python')


def run(cmd, **kw):
    print('$', ' '.join(str(c) for c in cmd)[:220], flush=True)
    subprocess.run(cmd, check=True, **kw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('proj')
    ap.add_argument('--name', default=None)
    ap.add_argument('--concurrency', type=int, default=8)
    ap.add_argument('--skip-build', action='store_true')
    ap.add_argument('--frames', default=None, help='frame range for a partial test render, e.g. 0-299')
    ap.add_argument('--audio-only', action='store_true', help='reuse the last rendered video; only re-mix + mux')
    ap.add_argument('--approved', action='store_true', help='the user approved work/<proj>/storyboard.jpg')
    a = ap.parse_args()

    proj = Path(a.proj).resolve()
    name = a.name or proj.name
    if not (a.frames or a.audio_only):
        sb = proj / 'storyboard.jpg'
        newer = [f.name for f in (proj / 'plan.json', proj / 'captions.txt')
                 if f.exists() and sb.exists() and f.stat().st_mtime > sb.stat().st_mtime]
        if not sb.exists() or newer:
            sys.exit(f'storyboard {"missing" if not sb.exists() else "older than " + ", ".join(newer)}: run '
                     f'python3 tools/storyboard.py {a.proj}, show it to the user and wait for their OK')
        if not a.approved:
            sys.exit('full renders need the user\'s OK on storyboard.jpg - re-run with --approved once they said yes')
    if not a.skip_build:
        run([sys.executable, str(ROOT / 'tools' / 'build_edit.py'), str(proj)])
    edit = json.loads((proj / 'edit.json').read_text())
    run([PY, str(ROOT / 'tools' / 'mix_audio.py'), str(proj)])

    silent = proj / ('partial_video.mp4' if a.frames else 'render_video.mp4')
    if a.audio_only and not silent.exists():
        sys.exit('no previous render_video.mp4 - run without --audio-only first')
    t0 = time.time()
    cmd = ['npx', 'remotion', 'render', 'src/index.ts', 'Reel', str(silent), f'--props={proj / "edit.json"}', '--muted',
           '--codec=h264', '--crf=16', '--pixel-format=yuv420p', '--color-space=bt709', '--image-format=jpeg',
           '--jpeg-quality=92', f'--concurrency={a.concurrency}', '--log=warn']
    if a.frames:
        cmd.append(f'--frames={a.frames}')
    if not a.audio_only:
        run(cmd, cwd=ROOT / 'renderer')
        print(f'video rendered in {time.time() - t0:.0f}s')

    out_dir = proj if a.frames else ROOT / 'output'
    out_dir.mkdir(exist_ok=True)
    variants = [('mix.wav', 'partial.mp4' if a.frames else f'{name}.mp4')]
    if edit.get('music') and not a.frames:
        variants.append(('mix_nomusic.wav', f'{name}_nomusic.mp4'))
    for wav, mp4 in variants:
        run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(silent), '-i', str(proj / wav), '-map', '0:v',
             '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart',
             str(out_dir / mp4)])
        print(f'-> {(out_dir / mp4).relative_to(ROOT)}', flush=True)
    if a.frames:
        return
    if proj.name.startswith('eval_'):  # eval runs are logged by tools/eval.py collect, not as examples
        print('eval project: no examples/ copy or token row - finish with the QA note; the user runs tools/eval.py collect')
        return
    for tool, args in (('tokens.py', ['log', str(proj), '--name', name]), ('publish.py', [name, '--project', str(proj)])):
        subprocess.run([sys.executable, str(ROOT / 'tools' / tool), *args], check=False)  # never break a finished render


if __name__ == '__main__':
    main()
