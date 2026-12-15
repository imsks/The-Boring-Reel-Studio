"""ffmpeg, ffprobe and contact sheets in one module: every probe, decode, frame grab and frame grid goes through here."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .studio import ASSETS, ReelError

# --- ffmpeg / ffprobe ------------------------------------------------------------------------------------------------

QUIET = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y']


def ffmpeg(*args, **kw) -> subprocess.CompletedProcess:
    """Run ffmpeg showing errors only; raises CalledProcessError when it fails."""
    return subprocess.run([*QUIET, *map(str, args)], check=True, **kw)


def probe(path, entries: str | None = None) -> dict:
    """ffprobe as JSON. `entries` like 'format=duration:stream=width,height'; default: every stream + the format."""
    show = ['-show_entries', entries] if entries else ['-show_streams', '-show_format']
    out = subprocess.run(['ffprobe', '-v', 'error', *show, '-of', 'json', str(path)], capture_output=True, text=True,
                         check=True).stdout
    return json.loads(out)


def duration(path) -> float:
    return float(probe(path, 'format=duration')['format']['duration'])


def video_size(path) -> tuple[int, int]:
    st = probe(path, 'stream=width,height')['streams']
    v = next(s for s in st if s.get('width'))
    return int(v['width']), int(v['height'])


def decode(path, sr: int, channels: int = 1):
    """Audio of any media file as float32 samples: shape (n,) for mono, (n, channels) otherwise."""
    import numpy as np

    raw = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', str(path), '-ac', str(channels), '-ar',
                          str(sr), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    samples = np.frombuffer(raw, dtype=np.float32)
    return samples.copy() if channels == 1 else samples.reshape(-1, channels)


def silencedetect(path, noise_db: float, min_s: float, start: float | None = None,
                  end: float | None = None) -> tuple[list[float], list[float]]:
    """(silence starts, silence ends) in seconds from `start` (or the file start), as ffmpeg's silencedetect reports."""
    window = ([] if start is None else ['-ss', str(start)]) + ([] if end is None else ['-to', str(end)])
    err = subprocess.run(['ffmpeg', '-hide_banner', *window, '-i', str(path), '-vn', '-af',
                          f'silencedetect=noise={noise_db}dB:d={min_s}', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    return ([float(x) for x in re.findall(r'silence_start: ([\d.]+)', err)],
            [float(x) for x in re.findall(r'silence_end: ([\d.]+)', err)])


def ebur128(path) -> tuple[float | None, float | None]:
    """(integrated loudness LUFS, true peak dBFS) of a media file."""
    err = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-af', 'ebur128=peak=true', '-f', 'null',
                          '-'], capture_output=True, text=True).stderr
    lufs, peak = re.findall(r'I:\s+(-?[\d.]+) LUFS', err), re.findall(r'Peak:\s+(-?[\d.]+|-inf) dBFS', err)
    return (float(lufs[-1]) if lufs else None), (float(peak[-1]) if peak and peak[-1] != '-inf' else None)


def grab_frame(video, t: float, width: int, dst: Path) -> None:
    ffmpeg('-ss', f'{t:.3f}', '-i', video, '-frames:v', '1', '-vf', f'scale={width}:-2', '-q:v', '3', dst)


def peak_db(path) -> float:
    out = subprocess.run(['ffmpeg', '-hide_banner', '-i', str(path), '-af', 'volumedetect', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    for line in out.splitlines():
        if 'max_volume' in line:
            return float(line.split(':')[1].split()[0])
    return 0.0


# --- contact sheets --------------------------------------------------------------------------------------------------

LABEL_FONTS = ('/System/Library/Fonts/Supplemental/Arial Bold.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
               'C:/Windows/Fonts/arialbd.ttf', str(ASSETS / 'fonts' / 'Inter.ttf'))


def label_font(size: int):
    from PIL import ImageFont

    for f in LABEL_FONTS:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def tile(tiles, cols: int, *, bg=(20, 20, 20), label_color=(255, 230, 0), decimals: int = 1):
    """[(seconds, PIL image), ...] -> one sheet image, each tile labelled with its time."""
    from PIL import Image, ImageDraw

    tw, th = tiles[0][1].size
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new('RGB', (tw * cols, th * rows), bg)
    draw = ImageDraw.Draw(sheet)
    font = label_font(max(14, tw // 12))
    for i, (t, im) in enumerate(tiles):
        x, y = (i % cols) * tw, (i // cols) * th
        sheet.paste(im, (x, y))
        label = f'{t:.{decimals}f}s'
        bx = draw.textbbox((0, 0), label, font=font)
        draw.rectangle([x + 4, y + 4, x + 12 + bx[2], y + 10 + bx[3]], fill=(0, 0, 0))
        draw.text((x + 8, y + 6), label, fill=label_color, font=font)
    return sheet


def frame_times(duration: float, every: float = 2.0, start: float = 0.0, end: float | None = None) -> list[float]:
    end = min(end if end is not None else duration, duration - 0.05)
    times, t = [], start
    while t <= end:
        times.append(t)
        t += every
    return times


def contact_sheet(video, out, *, every: float = 2.0, times=None, start: float = 0.0, end: float | None = None,
                  cols: int = 6, width: int = 270) -> tuple[int, tuple[int, int]]:
    """Grid of frames of `video` (every `every` s, or at `times`) -> `out`; returns (frames, sheet size)."""
    from PIL import Image

    dur = duration(video)
    times = list(times) if times else frame_times(dur, every, start, end)
    if not times:
        raise ReelError('no times')
    with tempfile.TemporaryDirectory() as td:
        tiles = []
        for i, t in enumerate(times):
            p = Path(td) / f'{i:04d}.jpg'
            grab_frame(video, min(t, dur - 0.05), width, p)
            tiles.append((t, Image.open(p).convert('RGB')))
        sheet = tile(tiles, cols)
        sheet.save(out, quality=85)
    return len(tiles), sheet.size


def open_file(path) -> None:
    """Show a file to the user (Preview on macOS, the default viewer elsewhere); never fails the pipeline."""
    import os
    import subprocess

    try:
        if sys.platform == 'darwin':
            subprocess.run(['open', str(path)], check=False)
        elif os.name == 'nt':
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            subprocess.run(['xdg-open', str(path)], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
