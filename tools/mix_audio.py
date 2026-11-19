#!/usr/bin/env python3
"""Final audio mix for an edit: voice + sound effects + (optional) ducked music bed, loudness-normalised.

  .venv/bin/python tools/mix_audio.py work/<proj>             # writes mix.wav (+ mix_nomusic.wav when music is set)

Reads edit.json: "voice" (wav), "sfx" [{t,name,gain,dur?}], "music" {"name": "<assets/music stem>", "gain_db": -12, "start": 0}
or {"src": "path.mp3"}; "duration". gain_db -12 (default) puts the bed ~16 dB under the voice; it is also
side-chain ducked under speech. Output: 48 kHz stereo, -14 LUFS, -1 dBTP.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
SR = 48000


def load_stereo(path):
    raw = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', str(path), '-ac', '2', '-ar', str(SR),
                          '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)


def main():
    proj = Path(sys.argv[1])
    edit = json.loads((proj / 'edit.json').read_text())
    n = int(edit['duration'] * SR) + SR // 2
    fx = np.zeros((n, 2), dtype=np.float32)
    cache = {}
    for s in edit.get('sfx', []):
        name = s['name']
        if name not in cache:
            cache[name] = load_stereo(ROOT / 'assets' / 'sfx' / f'{name}.wav')
        clip = cache[name] * float(s.get('gain', 0.5))
        if s.get('dur'):  # truncate long beds (e.g. typing) to the animation length with a 60 ms fade
            clip = clip[: int(s['dur'] * SR)].copy()
            fade = min(len(clip), int(0.06 * SR))
            clip[len(clip) - fade:] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]
        i0 = max(0, int(s['t'] * SR))
        i1 = min(n, i0 + len(clip))
        fx[i0:i1] += clip[: i1 - i0]
    sf.write(str(proj / 'sfx.wav'), fx, SR)

    voice = ROOT / edit['voice'] if edit.get('voice') else None
    inputs, chains, mixes = [], [], []
    if voice:
        inputs += ['-i', str(voice)]
        chains.append(f'[{len(inputs) // 2 - 1}:a]aformat=channel_layouts=stereo,aresample={SR},apad[voice]')
    inputs += ['-i', str(proj / 'sfx.wav')]
    chains.append(f'[{len(inputs) // 2 - 1}:a]aresample={SR}[fx]')
    dur = edit['duration']

    def render(out, with_music):
        ch = list(chains)
        ins = list(inputs)
        parts = ['[voice]', '[fx]'] if voice else ['[fx]']
        music = edit.get('music')
        if with_music and music:
            src = ROOT / music['src'] if music.get('src') else ROOT / 'assets' / 'music' / f"{music['name']}.mp3"
            ins += ['-stream_loop', '-1', '-i', str(src)]
            k = len([x for x in ins if x == '-i']) - 1
            g = music.get('gain_db', -12)
            fade_out = max(0.0, dur - 1.5)
            ch.append(f"[{k}:a]atrim=start={music.get('start', 0)},asetpts=PTS-STARTPTS,aresample={SR},"
                      f"aformat=channel_layouts=stereo,volume={g}dB,afade=t=in:d=0.8,afade=t=out:st={fade_out}:d=1.5[mraw]")
            if voice:
                ch[0] = ch[0].replace('[voice]', '[voice0]') + ';[voice0]asplit=2[voice][vkey]'
                ch.append('[mraw][vkey]sidechaincompress=threshold=0.03:ratio=5:attack=30:release=450:makeup=1[music]')
            else:
                ch.append('[mraw]anull[music]')
            parts.append('[music]')
        ch.append(f"{''.join(parts)}amix=inputs={len(parts)}:normalize=0:duration=longest,atrim=0:{dur},"
                  f"loudnorm=I=-14:TP=-1.0:LRA=11,aresample={SR}[out]")
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *ins, '-filter_complex', ';'.join(ch),
                        '-map', '[out]', '-ac', '2', '-ar', str(SR), '-c:a', 'pcm_s16le', str(out)], check=True)

    render(proj / 'mix.wav', with_music=True)
    if edit.get('music'):
        render(proj / 'mix_nomusic.wav', with_music=False)
    print(f"mix.wav ({dur:.2f}s){' + mix_nomusic.wav' if edit.get('music') else ''} | {len(edit.get('sfx', []))} sfx")


if __name__ == '__main__':
    main()
