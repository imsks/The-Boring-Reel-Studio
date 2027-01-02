"""Template thumbnails: a face frame from the item's video (ffmpeg) + <= 4 big words + an optional stamp, rendered by
the Remotion `Thumbnail` composition (renderer/src/Thumbnail.tsx) as a 1280x720 PNG under 2 MB (JPEG if the PNG is
too big). Files go to work/<project>/thumbnails/ (or ~/.config/reelstudio/thumbnails/<item>/ without a project).
"""
from __future__ import annotations

import base64
import json
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from ..studio import RENDERER, ROOT, ReelError
from .checks import THUMB_MAX_BYTES, THUMB_MAX_WORDS, THUMB_SIZE, thumb_words
from .db import DB, home

Run = Callable[..., object]


def frame_cmd(video, at: float, out) -> list[str]:
    """One frame at `at` s, at most 1920x1080 (aspect kept); the composition crops it."""
    return ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{max(at, 0):.2f}', '-i', str(video),
            '-frames:v', '1', '-vf', 'scale=w=1920:h=1080:force_original_aspect_ratio=decrease', '-q:v', '3', str(out)]


def still_cmd(props_path, out) -> list[str]:
    return ['npx', 'remotion', 'still', 'src/index.ts', 'Thumbnail', str(out), f'--props={props_path}', '--frame=0',
            '--image-format=png', '--log=warn']


def build_props(frame: Path | None, text: str, *, stamp: str = '', side: str = 'left', accent: str = '#C8F73E',
                ink: str = '#0E0E0E') -> dict:
    text = ' '.join((text or '').split())
    n = thumb_words(text)
    if not 0 < n <= THUMB_MAX_WORDS:
        raise ReelError(f'thumbnail text needs 1-{THUMB_MAX_WORDS} words (got {n}): big and readable on a phone')
    if len(stamp or '') > 10:
        raise ReelError('the stamp is a grade or a number (e.g. 4/10, $500): 10 characters max')
    if side not in ('left', 'right'):
        raise ReelError('side is left or right')
    image = ''
    if frame:
        image = 'data:image/jpeg;base64,' + base64.b64encode(Path(frame).read_bytes()).decode()
    return {'image': image, 'text': text, 'stamp': (stamp or '').strip(), 'side': side, 'accent': accent, 'ink': ink}


def source_video(item: dict) -> Path:
    """The best video to grab the face from: a target's file, an output, the project's video, the source."""
    cands = [t.get('file') for t in item.get('targets', []) if t['platform'] == 'youtube_long']
    cands += [t.get('file') for t in item.get('targets', [])] + list(item.get('outputs') or [])
    if item.get('project'):
        cands.append(f'{item["project"]}/video.mp4')
    cands.append(item.get('source'))
    for c in cands:
        if c and (ROOT / c).is_file():
            return (ROOT / c).resolve()
    raise ReelError('no video for this item yet (render it, or set the target file / source video)')


def thumbs_dir(item: dict) -> Path:
    proj = ROOT / item['project'] if item.get('project') else None
    d = proj / 'thumbnails' if proj and proj.is_dir() else home() / 'thumbnails' / str(item['id'])
    d.mkdir(parents=True, exist_ok=True)
    return d


def shrink(path: Path) -> Path:
    """Over 2 MB -> the same picture as a JPEG (YouTube takes both)."""
    if path.stat().st_size < THUMB_MAX_BYTES:
        return path
    from PIL import Image

    out = path.with_suffix('.jpg')
    with Image.open(path) as im:
        rgb = im.convert('RGB')
        for q in (92, 85, 75, 65):
            rgb.save(out, 'JPEG', quality=q, optimize=True, progressive=True)
            if out.stat().st_size < THUMB_MAX_BYTES:
                break
    path.unlink()
    return out


def make_thumbnail(db: DB, item_id: int, *, at: float, text: str, stamp: str | None = None, side: str | None = None,
                   run: Run = subprocess.run) -> dict:
    """Frame -> props -> Remotion still -> checked file -> a thumbnail row (not chosen yet)."""
    item = db.item(item_id)
    cfg = db.settings()['thumbnail']
    video = source_video(item)
    out_dir = thumbs_dir(item)
    stem = f'thumb-{time.strftime("%Y%m%d-%H%M%S")}-{int(at * 10)}'
    frame = out_dir / f'{stem}.frame.jpg'
    props_path = out_dir / f'{stem}.props.json'
    png = out_dir / f'{stem}.png'
    try:
        run(frame_cmd(video, at, frame), check=True, capture_output=True)
        props = build_props(frame, text, stamp=stamp if stamp is not None else cfg.get('stamp', ''),
                            side=side or cfg.get('side') or 'left', accent=cfg.get('accent') or '#C8F73E',
                            ink=cfg.get('ink') or '#0E0E0E')
        props_path.write_text(json.dumps(props))
        run(still_cmd(props_path, png), cwd=RENDERER, check=True, capture_output=True)
    finally:
        for f in (frame, props_path):
            f.unlink(missing_ok=True)
    if not png.exists():
        raise ReelError('the renderer wrote no thumbnail')
    path = shrink(png)
    from PIL import Image

    with Image.open(path) as im:
        w, h = im.size
    if (w, h) != THUMB_SIZE:
        raise ReelError(f'thumbnail came out {w}x{h}, expected {THUMB_SIZE[0]}x{THUMB_SIZE[1]}')
    tid = db.add_thumbnail(item_id, path, at=at, text=props['text'], stamp=props['stamp'], width=w, height=h,
                           size=path.stat().st_size)
    return db.thumbnail(tid)
