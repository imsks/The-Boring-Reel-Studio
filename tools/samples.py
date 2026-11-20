#!/usr/bin/env python3
"""Style samples: download reels (Instagram, YouTube, TikTok, X, ... via yt-dlp) into samples/ and keep the catalog.

  python3 tools/samples.py add <url> [<url> ...] [--name <style-name>] [--cookies-from-browser chrome]
  python3 tools/samples.py rename <old-name> <new-name>

add     -> samples/<name>.mp4 (H.264 <=1080p when available) + samples/<name>.jpg (contact sheet, open this instead of
           the video) + a row in samples/README.md. Without --name the file is called <platform>-<handle>-<id>; look at
           the sheet, then `rename` it to a style-first kebab name (e.g. quote-card-small-captions).
rename  -> renames the video + sheet and updates samples/README.md and styles/*.json.
Instagram usually works without login; if it asks for one, add --cookies-from-browser chrome|safari|brave|firefox
(or set REEL_COOKIES_BROWSER) to reuse that browser's login (macOS asks once for Keychain access).
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / 'samples'
CATALOG = SAMPLES / 'README.md'
YTDLP = ROOT / '.venv' / 'bin' / 'yt-dlp'
PLATFORM = {'instagram': 'ig', 'youtube': 'yt', 'tiktok': 'tt', 'twitter': 'x', 'facebook': 'fb'}
NEEDS_LOGIN = re.compile(r'login|log in|cookies|rate.?limit|not available|empty media|private', re.I)
HEADER = """# Style samples

Reference reels for prompts like *"edit ~/Downloads/raw.mp4 like samples/<name>.mp4"*. Each video has a same-name
contact sheet (`<name>.jpg`) - open the sheet, not the video. Where a matching preset exists, `"preset": "<name>"` in
plan.json reproduces the look (`styles/<name>.json`). Add more with `python3 tools/samples.py add <url>`.
Third-party reels are private references: drop this folder before open-sourcing (docs/TECHNICAL.md "Open-sourcing").

| sample | look | preset | source | length |
|---|---|---|---|---|
"""


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', str(s).lower()).strip('-')[:40] or 'x'


def ytdlp(*args, cookies=None):
    cmd = [str(YTDLP), '--no-playlist', '--no-warnings', *args]
    runtime = next((r for r in ('deno', 'node') if shutil.which(r)), None)
    if runtime:  # YouTube needs a JS runtime; yt-dlp only looks for deno by default
        cmd[1:1] = ['--js-runtimes', runtime]
    if cookies:
        cmd[1:1] = ['--cookies-from-browser', cookies]
    return subprocess.run(cmd, capture_output=True, text=True)


def fetch_info(url, cookies):
    r = ytdlp('--dump-single-json', url, cookies=cookies)
    if r.returncode and not cookies and NEEDS_LOGIN.search(r.stderr):
        browser = os.environ.get('REEL_COOKIES_BROWSER', 'chrome')
        print(f'{url}: needs a login, retrying with {browser} cookies', file=sys.stderr)
        return fetch_info(url, browser)
    if r.returncode:
        sys.exit(f'yt-dlp failed for {url}:\n{r.stderr.strip()[-800:]}')
    return json.loads(r.stdout), cookies


def add(url, name, cookies):
    info, cookies = fetch_info(url, cookies)
    platform = PLATFORM.get(info.get('extractor_key', '').lower(), slug(info.get('extractor_key', 'web')))
    handle = str(info.get('channel') or info.get('uploader_id') or info.get('uploader') or 'unknown').lstrip('@')
    name = slug(name) if name else f'{platform}-{slug(handle)}-{slug(info["id"])}'
    out = SAMPLES / f'{name}.mp4'
    if out.exists():
        sys.exit(f'{out.relative_to(ROOT)} already exists - pass --name to pick another name')
    SAMPLES.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as f:
        json.dump(info, f)
    try:  # reuse the extracted info: no second extraction, same format list
        r = ytdlp('--load-info-json', f.name, '-S', 'vcodec:h264,res:1080,acodec:m4a', '--merge-output-format', 'mp4',
                  '--remux-video', 'mp4', '-o', str(SAMPLES / f'{name}.%(ext)s'), cookies=cookies)
    finally:
        os.unlink(f.name)
    if r.returncode or not out.exists():
        sys.exit(f'download failed for {url}:\n{r.stderr.strip()[-800:]}')

    dur, w, h = probe(out)  # the saved file, not yt-dlp's default "best" format
    every = max(1.0, round(dur / 24 * 2) / 2)  # ~24 frames like edited/tech-talking-head.jpg
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'contact_sheet.py'), str(out), '-o', str(out.with_suffix('.jpg')),
                    '--every', str(every), '--cols', '8', '--width', '200'], check=True, stdout=subprocess.DEVNULL)
    page = (info.get('channel_url') or info.get('uploader_url')
            or (f'https://www.instagram.com/{handle}/' if platform == 'ig' else url))
    link = info.get('webpage_url', url)
    if platform != 'yt':  # drop share-tracking params (?igsh=, ?dmpr=, ?is_from_webapp=); YouTube keeps ?v=
        link = link.split('?')[0]
    row = (f'| [{name}.mp4]({name}.mp4) · [sheet]({name}.jpg) | TODO: describe the look | - | '
           f'[@{handle}]({page}) · [{info.get("extractor_key", "web")}]({link}) | {dur:.0f} s |\n')
    text = CATALOG.read_text() if CATALOG.exists() else HEADER
    CATALOG.write_text(text + row)
    print(f'samples/{name}.mp4  {dur:.1f}s {w}x{h}  {out.stat().st_size / 1e6:.1f} MB  @{handle} ({info.get("extractor_key")})'
          f'\nsheet: samples/{name}.jpg')


def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height:format=duration', '-of', 'json', str(path)],
                       capture_output=True, text=True, check=True)
    info = json.loads(r.stdout)
    st = (info.get('streams') or [{}])[0]
    return float(info['format'].get('duration') or 0), st.get('width'), st.get('height')


def rename(old, new):
    old, new = Path(old).stem, slug(Path(new).stem)
    src = next(SAMPLES.glob(f'{old}.*'), None)
    if not src:
        sys.exit(f'no samples/{old}.*')
    for p in list(SAMPLES.glob(f'{old}.*')):
        dst = p.with_name(new + p.suffix.lower())
        if dst.exists():
            sys.exit(f'{dst.relative_to(ROOT)} already exists')
        p.rename(dst)
    word = re.compile(rf'(?<![\w-]){re.escape(old)}(?![\w-])')
    for f in [CATALOG, *sorted((ROOT / 'styles').glob('*.json'))]:
        if f.exists() and word.search(f.read_text()):
            f.write_text(word.sub(new, f.read_text()))
    print(f'samples/{old}.* -> samples/{new}.*')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a_add = sub.add_parser('add')
    a_add.add_argument('urls', nargs='+')
    a_add.add_argument('--name', help='style-first kebab name (only with a single url)')
    a_add.add_argument('--cookies-from-browser', dest='cookies', default=None)
    a_ren = sub.add_parser('rename')
    a_ren.add_argument('old')
    a_ren.add_argument('new')
    a = ap.parse_args()
    if a.cmd == 'add':
        if a.name and len(a.urls) > 1:
            sys.exit('--name works with a single url')
        if not YTDLP.exists():
            sys.exit('yt-dlp missing: run tools/setup.sh (or uv pip install --python .venv/bin/python -r pyproject.toml)')
        for url in a.urls:
            add(url, a.name, a.cookies)
    else:
        rename(a.old, a.new)


if __name__ == '__main__':
    main()
