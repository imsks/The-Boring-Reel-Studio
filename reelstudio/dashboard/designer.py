"""The thumbnail designer: a photo (your library or a clean frame of the video), an optional background-free cutout
(rembg, local), <= 4 words + a stamp, rendered in several layouts at once by the Remotion `Thumbnail` composition
(renderer/scripts/thumbs.mjs: one bundle, one still per layout) as 1280x720 PNGs under 2 MB.

  ~/.config/reelstudio/photos/<id>.png       the library (uploads are converted to PNG, at most 1600 px)
  ~/.config/reelstudio/photos/<id>.cut.png   its cutout (cached), <id>.json its name and source
  ~/.config/reelstudio/thumbnails/designs/   the rendered variants
Cutouts run `python -m reelstudio.dashboard.designer cutout <in> <out>` in a subprocess (rembg + onnxruntime stay out
of the daemon's memory); the model downloads once into assets/models/rembg/.
"""
from __future__ import annotations

import base64
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

from ..studio import ASSETS, RENDERER, ROOT, ReelError, load_profile
from .checks import THUMB_MAX_BYTES, THUMB_SIZE
from .db import DB, home
from .reels import save_stream
from .thumbnails import build_props, shrink

PHOTO_ID = re.compile(r'^[0-9a-f]{12}$')
PHOTO_EXT = {'.jpg', '.jpeg', '.png', '.heic', '.heif', '.webp'}
MAX_PHOTO_BYTES = 80 * 1024 * 1024
MAX_SIDE = 1600
LAYOUTS = {'face-left': 'Face left, big text right', 'text-top': 'Big text on top, face bottom-right',
           'stamp': 'Face + big number', 'split': 'Split contrast'}
REMBG_MODEL = 'isnet-general-use'
MODELS = ASSETS / 'models' / 'rembg'
Run = Callable[..., object]


# --- the photo library -----------------------------------------------------------------------------------------------

def photos_dir() -> Path:
    d = home() / 'photos'
    d.mkdir(parents=True, exist_ok=True)
    return d


def photo_path(pid: str, cut: bool = False) -> Path:
    """Only ids we generated map to a file: nothing a request sends can point outside the library."""
    if not PHOTO_ID.match(pid or ''):
        raise ReelError('bad photo id')
    return photos_dir() / f'{pid}{".cut" if cut else ""}.png'


def photo_info(pid: str) -> dict:
    p = photo_path(pid)
    if not p.is_file():
        raise ReelError('that photo is gone')
    meta = {}
    try:
        meta = json.loads(p.with_suffix('.json').read_text())
    except (OSError, ValueError):
        pass
    return {'id': pid, 'name': meta.get('name', pid), 'source': meta.get('source', 'upload'), 'created': meta.get('created', 0),
            'cut': photo_path(pid, True).is_file(), 'url': f'/api/photos/{pid}/image', 'cut_url': f'/api/photos/{pid}/image?cut=1'}


def list_photos() -> list[dict]:
    out = []
    for p in photos_dir().glob('*.png'):
        if PHOTO_ID.match(p.stem):
            out.append(photo_info(p.stem))
    return sorted(out, key=lambda x: -x['created'])


def _to_png(src: Path, dest: Path, run: Run = subprocess.run) -> tuple[int, int]:
    """Any jpg/png/webp/heic -> an upright RGB(A) PNG, at most MAX_SIDE px."""
    from PIL import Image, ImageOps

    if src.suffix.lower() in ('.heic', '.heif'):
        try:
            import pillow_heif  # type: ignore[import-not-found]

            pillow_heif.register_heif_opener()
        except ImportError:
            if not shutil.which('sips'):
                raise ReelError('HEIC needs macOS (sips) or `pip install pillow-heif`; or export the photo as JPG') from None
            tmp = src.with_suffix('.sips.png')
            run(['sips', '-s', 'format', 'png', str(src), '--out', str(tmp)], check=True, capture_output=True)
            src = tmp
    try:
        with Image.open(src) as im:
            im = ImageOps.exif_transpose(im)
            im = im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'P') else 'RGB')
            im.thumbnail((MAX_SIDE, MAX_SIDE))
            im.save(dest, 'PNG', optimize=True)
            return im.size
    except OSError as e:
        raise ReelError('that file is not a photo I can read (jpg, png, heic, webp)') from e
    finally:
        if src.name.endswith('.sips.png'):
            src.unlink(missing_ok=True)


def _new(name: str, source: str) -> tuple[str, Path]:
    pid = secrets.token_hex(6)
    meta = {'name': Path(name).name[:80], 'source': source, 'created': time.time()}
    photo_path(pid).with_suffix('.json').write_text(json.dumps(meta))
    return pid, photo_path(pid)


def save_upload(stream, length: int, filename: str, run: Run = subprocess.run) -> dict:
    ext = Path(filename or '').suffix.lower()
    if ext not in PHOTO_EXT:
        raise ReelError(f'photos only ({", ".join(sorted(PHOTO_EXT))})')
    if length > MAX_PHOTO_BYTES:
        raise ReelError('that photo is too big (80 MB max)')
    pid, dest = _new(filename, 'upload')
    raw = dest.with_name(f'{pid}.upload{ext}')
    try:
        save_stream(stream, length, raw)
        _to_png(raw, dest, run)
    except BaseException:
        delete_photo(pid)
        raise
    finally:
        raw.unlink(missing_ok=True)
    return photo_info(pid)


def frame_cmd(video: Path, at: float, out, width: int | None = None) -> list[str]:
    scale = f'scale={width}:-2' if width else 'scale=w=1920:h=1920:force_original_aspect_ratio=decrease'
    return ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', f'{max(at, 0):.2f}', '-i', str(video),
            '-frames:v', '1', '-vf', scale, *(['-f', 'image2pipe', '-vcodec', 'mjpeg', '-q:v', '5'] if out == '-' else []), str(out)]


def frame_preview(video: Path, at: float, run: Run = subprocess.run) -> bytes:
    r = run(frame_cmd(video, at, '-', width=640), capture_output=True, timeout=30)
    if getattr(r, 'returncode', 1) or not r.stdout:
        raise ReelError('could not read a frame there')
    return r.stdout


def save_frame(video: Path, at: float, run: Run = subprocess.run) -> dict:
    pid, dest = _new(f'{video.name} @ {at:.1f}s', 'frame')
    tmp = dest.with_name(f'{pid}.frame.png')
    try:
        run(frame_cmd(video, at, tmp), check=True, capture_output=True, timeout=60)
        _to_png(tmp, dest, run)
    except BaseException:
        delete_photo(pid)
        raise
    finally:
        tmp.unlink(missing_ok=True)
    return photo_info(pid)


def delete_photo(pid: str) -> None:
    p = photo_path(pid)
    for f in (p, photo_path(pid, True), p.with_suffix('.json')):
        f.unlink(missing_ok=True)


# --- cutout (rembg, optional) ----------------------------------------------------------------------------------------

def rembg_available() -> bool:
    importlib.invalidate_caches()
    return importlib.util.find_spec('rembg') is not None


def install_cmd() -> list[str]:
    if importlib.util.find_spec('pip'):
        return [sys.executable, '-m', 'pip', 'install', 'rembg[cpu]']
    uv = shutil.which('uv')
    if uv:
        return [uv, 'pip', 'install', '--python', sys.executable, 'rembg[cpu]']
    raise ReelError('neither pip nor uv is available: run `pip install "rembg[cpu]"` in the studio .venv yourself')


def cutout_cmd(src: Path, dest: Path) -> list[str]:
    return [sys.executable, '-m', 'reelstudio.dashboard.designer', 'cutout', str(src), str(dest)]


def cutout(pid: str, run: Run = subprocess.run, log=lambda s: None) -> Path:
    """The photo without its background (cached next to it)."""
    dest = photo_path(pid, True)
    if dest.is_file():
        return dest
    src = photo_path(pid)
    if not src.is_file():
        raise ReelError('that photo is gone')
    if not rembg_available():
        raise ReelError('background removal is not installed (press Install, ~1 min + a 170 MB model once)')
    MODELS.mkdir(parents=True, exist_ok=True)
    log('removing the background (the first time also downloads the model, ~170 MB)…')
    r = run(cutout_cmd(src, dest), capture_output=True, text=True, timeout=900, env={**os.environ, 'U2NET_HOME': str(MODELS)})
    if getattr(r, 'returncode', 1) or not dest.is_file():
        raise ReelError(f'the cutout failed: {(getattr(r, "stderr", "") or "")[-400:]}')
    return dest


def _cutout_main(src: str, dest: str) -> None:
    from PIL import Image
    from rembg import new_session, remove  # type: ignore[import-not-found]

    with Image.open(src) as im:
        out = remove(im.convert('RGB'), session=new_session(REMBG_MODEL), post_process_mask=True)
    box = out.getchannel('A').point(lambda a: 255 if a > 24 else 0).getbbox()
    if not box:
        raise SystemExit('no person/subject found in the photo')
    pad = 12
    out = out.crop((max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, out.width), min(box[3] + pad, out.height)))
    tmp = Path(dest).with_suffix('.tmp.png')
    out.save(tmp, 'PNG', optimize=True)
    tmp.replace(dest)


# --- variants ----------------------------------------------------------------------------------------------------------

def brand() -> tuple[str, str]:
    p = load_profile()
    return (p.brand[1].get('accent') or '#C8F73E'), '#0E0E0E'


def data_uri(path: Path) -> str:
    return 'data:image/png;base64,' + base64.b64encode(Path(path).read_bytes()).decode()


def variant_props(image: Path | None, text: str, *, stamp: str = '', layout: str, cutout: bool, accent: str,
                  ink: str = '#0E0E0E') -> dict:
    if layout not in LAYOUTS:
        raise ReelError(f'unknown layout {layout}')
    props = build_props(None, text, stamp=stamp, accent=accent, ink=ink)
    props.pop('side', None)
    return {**props, 'image': data_uri(image) if image else '', 'layout': layout, 'cutout': bool(cutout and image)}


def thumbs_cmd(jobs_path: Path) -> list[str]:
    return ['node', 'scripts/thumbs.mjs', str(jobs_path)]


def render_variants(db: DB, item_id: int, *, photo: str | None, use_cutout: bool, text: str, stamp: str = '',
                    layouts: list[str] | None = None, run: Run = subprocess.run, log=lambda s: None) -> dict:
    db.item(item_id)
    layouts = [lay for lay in (layouts or list(LAYOUTS)) if lay in LAYOUTS] or list(LAYOUTS)
    image, note = None, ''
    if photo:
        image = photo_path(photo)
        if not image.is_file():
            raise ReelError('that photo is gone')
        if use_cutout:
            try:
                image = cutout(photo, run, log)
            except ReelError as e:
                note = f'no cutout: {e}'
                use_cutout = False
                log(note)
    accent, ink = brand()
    batch = f'{item_id}-{time.strftime("%Y%m%d-%H%M%S")}'
    out_dir = home() / 'thumbnails' / 'designs' / batch
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [{'props': variant_props(image, text, stamp=stamp, layout=lay, cutout=use_cutout, accent=accent, ink=ink),
             'output': str(out_dir / f'{lay}.png')} for lay in layouts]
    jobs_path = out_dir / 'jobs.json'
    jobs_path.write_text(json.dumps(jobs))
    log(f'rendering {len(jobs)} variants…')
    try:
        run(thumbs_cmd(jobs_path), cwd=RENDERER, check=True, capture_output=True, timeout=600)
    finally:
        jobs_path.unlink(missing_ok=True)
    from PIL import Image

    made = []
    for lay, job in zip(layouts, jobs):
        p = Path(job['output'])
        if not p.is_file():
            continue
        p = shrink(p)
        with Image.open(p) as im:
            w, h = im.size
        size = p.stat().st_size
        tid = db.add_thumbnail(item_id, p, at=0, text=jobs[0]['props']['text'], stamp=jobs[0]['props']['stamp'], width=w,
                               height=h, size=size)
        made.append({**db.thumbnail(tid), 'layout': lay, 'label': LAYOUTS[lay], 'url': f'/api/thumbnails/{tid}/image',
                     'ok': (w, h) == THUMB_SIZE and size < THUMB_MAX_BYTES})
    if not made:
        raise ReelError('the renderer made no images')
    return {'thumbs': made, 'note': note}


def frame_sources(item: dict) -> list[dict]:
    """Videos to grab a frame from, the clean camera first (no captions or overlays in it)."""
    from .server import safe_media_path

    seen, out = set(), []

    def add(path: str, label: str) -> None:
        if path and path not in seen and safe_media_path(path):
            seen.add(path)
            try:
                from ..media import duration

                dur = duration(ROOT / path)
            except Exception:  # noqa: BLE001 - no ffprobe or an odd file: the scrubber just has no end
                dur = None
            out.append({'path': path, 'label': label, 'duration': dur})

    if item.get('project'):
        add(f'{item["project"]}/video.mp4', 'Clean camera (no captions or overlays)')
        name = Path(item['project']).name.replace('_', '-')
        add(f'output/{name}.mp4', f'Final video ({name}.mp4)')
    for f in [t.get('file') for t in item.get('targets', [])] + list(item.get('outputs') or []):
        add(f or '', f'Final video ({Path(f or "").name})')
    add(item.get('source') or '', 'Source video')
    return out


if __name__ == '__main__':  # python -m reelstudio.dashboard.designer cutout <in.png> <out.png>
    if len(sys.argv) == 4 and sys.argv[1] == 'cutout':
        _cutout_main(sys.argv[2], sys.argv[3])
    else:
        sys.exit('usage: python -m reelstudio.dashboard.designer cutout <in.png> <out.png>')
