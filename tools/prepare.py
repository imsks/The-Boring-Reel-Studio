#!/usr/bin/env python3
"""Step 1 of every edit: normalise the raw video into a project folder.

  python3 tools/prepare.py ~/Downloads/raw.mp4 --name my_reel [--fps 30] [--tighten 0.45] [--start 0 --end 0]
                           [--keep 0-37.4,52.1-55.3]

Creates work/<name>/:
  video.mp4    H.264 1080x1920, constant fps, BT.709 limited range, no audio (renderer input)
  voice.wav    48 kHz mono voice: rumble cut + gentle compression, -16 LUFS (mix input)
  audio16k.wav 16 kHz mono for transcription
  meta.json    {source, duration, fps, cuts}
--tighten S  removes pauses longer than S seconds (keeps 0.12 s of air each side) - use on raw, unedited takes.
--keep A-B,C-D  keeps only these source ranges, in order (picks the best of several retakes; cut in silences).
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def probe(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=width,height,color_range,codec_type',
                          '-of', 'json', str(path)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def keep_segments(src, start, end, thresh_s, noise_db=-35):
    err = subprocess.run(['ffmpeg', '-hide_banner', '-ss', str(start), '-to', str(end), '-i', str(src), '-vn',
                          '-af', f'silencedetect=noise={noise_db}dB:d={thresh_s}', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    st = [float(x) + start for x in re.findall(r'silence_start: ([\d.]+)', err)]
    en = [float(x) + start for x in re.findall(r'silence_end: ([\d.]+)', err)]
    keep, cur = [], start
    for a, b in zip(st, en):
        if a - cur > 0.05:
            keep.append((cur, a + 0.12))
        cur = max(cur, b - 0.12)
    if end - cur > 0.05:
        keep.append((cur, end))
    return [(round(a, 3), round(b, 3)) for a, b in keep]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('--name', required=True)
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--start', type=float, default=0.0)
    ap.add_argument('--end', type=float, default=0.0, help='0 = until the end')
    ap.add_argument('--tighten', type=float, default=0.0, help='cut pauses longer than this (s); 0 = off')
    ap.add_argument('--keep', default='', help='only these source ranges, e.g. "0-37.4,52.1-55.3" (best takes)')
    ap.add_argument('--crf', type=int, default=14)
    a = ap.parse_args()

    src = Path(a.src).expanduser().resolve()
    out = ROOT / 'work' / a.name
    out.mkdir(parents=True, exist_ok=True)
    info = probe(src)
    total = float(info['format']['duration'])
    end = a.end or total
    v = next(s for s in info['streams'] if s['codec_type'] == 'video')
    full_range = v.get('color_range') == 'pc'

    scale = (f"scale=1080:1920:force_original_aspect_ratio=increase:in_range={'full' if full_range else 'limited'}"
             ":out_range=limited:out_color_matrix=bt709,crop=1080:1920")
    ranges = [tuple(float(v) for v in r.split('-')) for r in a.keep.split(',')] if a.keep else [(a.start, end)]
    if a.tighten > 0 or a.keep:
        segs = [g for s, e in ranges for g in (keep_segments(src, s, e, a.tighten) if a.tighten > 0 else [(s, e)])]
        expr = '+'.join(f'between(t,{s},{e})' for s, e in segs)
        vf = f"select='{expr}',setpts=N/FRAME_RATE/TB,{scale},fps={a.fps},format=yuv420p"
        af = f"aselect='{expr}',asetpts=N/SR/TB"
        trim = []
    else:
        segs = [(a.start, end)]
        vf = f'{scale},fps={a.fps},format=yuv420p'
        af = 'anull'
        trim = ['-ss', str(a.start), '-to', str(end)]

    color = ['-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv']
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *trim, '-i', str(src), '-vf', vf, '-an',
                    '-c:v', 'libx264', '-preset', 'fast', '-crf', str(a.crf), '-g', str(a.fps), '-pix_fmt', 'yuv420p',
                    *color, '-movflags', '+faststart', str(out / 'video.mp4')], check=True)
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *trim, '-i', str(src), '-vn', '-af',
                    f'{af},highpass=f=70,acompressor=threshold=0.125:ratio=2.5:attack=8:release=160:makeup=1.4,'
                    'loudnorm=I=-16:TP=-1.5:LRA=9', '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le', str(out / 'voice.wav')],
                   check=True)
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(out / 'voice.wav'), '-ar', '16000',
                    '-ac', '1', str(out / 'audio16k.wav')], check=True)
    dur = float(probe(out / 'video.mp4')['format']['duration'])
    meta = {'source': str(src), 'duration': round(dur, 3), 'fps': a.fps, 'cuts': segs if a.tighten > 0 or a.keep else []}
    (out / 'meta.json').write_text(json.dumps(meta, indent=1))
    removed = sum(e - s for s, e in ranges) - dur
    note = [f'{len(ranges)} kept ranges'] if a.keep else []
    note += [f'tightened, removed {removed:.2f}s'] if a.tighten else []
    print(f'work/{a.name}: video.mp4 {dur:.2f}s @ {a.fps}fps' + (f' ({", ".join(note)})' if note else '')
          + ', voice.wav, audio16k.wav, meta.json')


if __name__ == '__main__':
    main()
