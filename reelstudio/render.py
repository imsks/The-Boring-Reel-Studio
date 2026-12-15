"""From plan to reel: the storyboard gate, preview stills, the audio mix, the final render and what runs after it.

  make_storyboard(project)  frames of the PLANNED edit every 3 s + one per overlay -> storyboard.jpg + timeline.
                            The user says "yes" before any full render; render() refuses without a storyboard newer
                            than plan.json and captions.txt. Eval projects keep every round in rounds/<n>/.
  render(project, ...)      compile -> mix (voice + sfx + ducked music, -14 LUFS) -> Remotion video -> output/<name>.mp4
                            (+ _nomusic.mp4) -> after-render hooks from studio.json: token-log, publish-example,
                            git-commit, git-push. frames="0-299" = quick partial test; audio_only = re-mix only.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import media
from .plan import Issue, check, compile_project, label, load_catalog
from .studio import ASSETS, EXAMPLES, OUTPUT, RENDERER, ROOT, Profile, Project, ReelError, load_json, load_profile, rel

# --- the Remotion renderer -------------------------------------------------------------------------------------------

def render_stills(edit: str, times: list[float], outdir: Path, scale: float) -> None:
    """Frames of `edit` (an edit.json path or "demo") at `times` -> outdir/<t:.2f>.jpg. Bundles once."""
    subprocess.run(['node', 'scripts/stills.mjs', edit, str(outdir), ','.join(map(str, times)), '--scale', str(scale)],
                   cwd=RENDERER, check=True, stdout=subprocess.DEVNULL)


def render_video(edit_path: Path, out: Path, *, frames: str | None = None, concurrency: int = 8) -> None:
    """Silent H.264 render of the whole edit (or a frame range like "0-299"); audio is muxed in afterwards."""
    cmd = ['npx', 'remotion', 'render', 'src/index.ts', 'Reel', str(out), f'--props={edit_path}', '--muted',
           '--codec=h264', '--crf=16', '--pixel-format=yuv420p', '--color-space=bt709', '--image-format=jpeg',
           '--jpeg-quality=92', f'--concurrency={concurrency}', '--log=warn']
    if frames:
        cmd.append(f'--frames={frames}')
    print('$', ' '.join(cmd)[:220], flush=True)
    subprocess.run(cmd, cwd=RENDERER, check=True)


# --- preview stills --------------------------------------------------------------------------------------------------

DEMO = RENDERER / 'src' / 'demo-edit.json'


def edit_duration(edit: str) -> float:
    return load_json(DEMO if edit == 'demo' else edit)['duration']


def render_sheet(edit: str, times: list[float], out, cols: int = 6, scale: float = 0.3,
                 label_color=(200, 247, 62), decimals: int = 2) -> tuple[int, int]:
    """Render `times` (s) of `edit` (edit.json path or "demo") with Remotion and tile them into `out`."""
    from PIL import Image

    edit = edit if edit == 'demo' else str(Path(edit).resolve())
    with tempfile.TemporaryDirectory() as td:
        render_stills(edit, times, Path(td), scale)
        tiles = [(t, Image.open(Path(td) / f'{t:.2f}.jpg').convert('RGB')) for t in times]
        sheet = media.tile(tiles, cols, bg=(25, 25, 25), label_color=label_color, decimals=decimals)
        sheet.save(out, quality=88)
    return sheet.size


def even_times(duration: float, step: float = 2.0, offset: float = 0.4) -> list[float]:
    return [round(i * step + offset, 2) for i in range(int(duration / step) + 1) if i * step + offset < duration]


# --- storyboard (the approval gate) ----------------------------------------------------------------------------------

@dataclass
class Storyboard:
    path: Path
    lines: list[str]
    issues: list[Issue] = field(default_factory=list)


def storyboard_times(edit: dict, every: float) -> list[float]:
    dur = edit['duration']
    overlays = [o for o in edit.get('overlays', []) if o['type'] != 'flash']
    marks = sorted({round(min(o['e'] - 0.05, o['s'] + min(0.8, (o['e'] - o['s']) / 2)), 2) for o in overlays})
    grid = [round(i * every + 0.5, 2) for i in range(int(dur / every) + 1) if i * every + 0.5 < dur]
    return sorted(marks + [t for t in grid if all(abs(t - m) > every * 0.3 for m in marks)])


def keep_round(project: Project, lines: list[str]) -> Path:
    """Eval projects: copy this round's plan, captions and sheet to rounds/<n>/ (tools for scoring every round)."""
    rnd = project / 'rounds' / str(len(list(project.dir.glob('rounds/*'))) + 1)
    rnd.mkdir(parents=True)
    for f in ('plan.json', 'captions.txt', 'storyboard.jpg'):
        if (project / f).exists():
            shutil.copy2(project / f, rnd / f)
    (rnd / 'timeline.txt').write_text('\n'.join(lines) + '\n')
    return rnd


def make_storyboard(project: Project, studio: Profile | None = None, every: float = 3.0, show: bool = True) -> Storyboard:
    result = compile_project(project, studio)
    print(result.summary, flush=True)
    edit = result.edit
    issues = check(edit, load_catalog())
    errors = [i for i in issues if i.level == 'error']
    if errors:
        raise ReelError('fix the plan before the storyboard:\n' + '\n'.join(f'  {i}' for i in issues))
    times = storyboard_times(edit, every)
    out = project / 'storyboard.jpg'
    w, h = render_sheet(str(project / 'edit.json'), times, out, cols=8, scale=200 / edit.get('width', 1080),
                                label_color=(255, 230, 0), decimals=1)
    overlays = [o for o in edit.get('overlays', []) if o['type'] != 'flash']
    lines = [f'storyboard: {rel(out)} ({len(times)} frames, {w}x{h}) | {edit["duration"]:.1f}s | {len(overlays)} overlays']
    lines += [f'  {o["s"]:6.1f}-{o["e"]:<6.1f} {label(o)}' for o in sorted(overlays, key=lambda o: o['s'])]
    if project.is_eval:  # evals score every round, not just the last one
        keep_round(project, lines)
    if show:
        media.open_file(out)
    return Storyboard(out, lines, issues)


def storyboard_is_current(project: Project) -> tuple[bool, str]:
    """(storyboard newer than plan.json and captions.txt?, why not)."""
    sb = project / 'storyboard.jpg'
    if not sb.exists():
        return False, 'missing'
    newer = [f.name for f in (project / 'plan.json', project / 'captions.txt') if f.exists() and f.stat().st_mtime > sb.stat().st_mtime]
    return (not newer), ('older than ' + ', '.join(newer)) if newer else ''


# --- audio mix -------------------------------------------------------------------------------------------------------

SR = 48000


def _sfx_track(edit: dict, n: int):
    import numpy as np

    fx = np.zeros((n, 2), dtype=np.float32)
    cache = {}
    for s in edit.get('sfx', []):
        name = s['name']
        if name not in cache:
            cache[name] = media.decode(ASSETS / 'sfx' / f'{name}.wav', SR, channels=2)
        clip = cache[name] * float(s.get('gain', 0.5))
        if s.get('dur'):  # truncate long beds (e.g. typing) to the animation length with a 60 ms fade
            clip = clip[: int(s['dur'] * SR)].copy()
            fade = min(len(clip), int(0.06 * SR))
            clip[len(clip) - fade:] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]
        i0 = max(0, int(s['t'] * SR))
        i1 = min(n, i0 + len(clip))
        fx[i0:i1] += clip[: i1 - i0]
    return fx


def mix(project: Project) -> list[str]:
    import soundfile as sf

    edit = project.edit()
    n = int(edit['duration'] * SR) + SR // 2
    sf.write(str(project / 'sfx.wav'), _sfx_track(edit, n), SR)

    voice = ROOT / edit['voice'] if edit.get('voice') else None
    inputs, chains = [], []
    if voice:
        inputs += ['-i', str(voice)]
        chains.append(f'[{len(inputs) // 2 - 1}:a]aformat=channel_layouts=stereo,aresample={SR},apad[voice]')
    inputs += ['-i', str(project / 'sfx.wav')]
    chains.append(f'[{len(inputs) // 2 - 1}:a]aresample={SR}[fx]')
    dur = edit['duration']

    def render(out, with_music):
        ch, ins = list(chains), list(inputs)
        parts = ['[voice]', '[fx]'] if voice else ['[fx]']
        music = edit.get('music')
        if with_music and music:
            src = ROOT / music['src'] if music.get('src') else ASSETS / 'music' / f"{music['name']}.mp3"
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

    render(project / 'mix.wav', with_music=True)
    outs = ['mix.wav']
    if edit.get('music'):
        render(project / 'mix_nomusic.wav', with_music=False)
        outs.append('mix_nomusic.wav')
    print(f"mix.wav ({dur:.2f}s){' + mix_nomusic.wav' if edit.get('music') else ''} | {len(edit.get('sfx', []))} sfx")
    return outs


# --- publish to examples/ --------------------------------------------------------------------------------------------

INDEX = EXAMPLES / 'README.md'
HEADER = """# Examples

Finished reels made with this pipeline: compact H.264 copies (the full-quality masters stay in `output/`, untracked).
Each has a contact sheet (`<name>.jpg`), its plan in `work/<project>/` and its token cost in
[logs/token_usage.csv](../logs/token_usage.csv). The `publish-example` render hook adds/updates a row after every full
render.

| reel | style | length | tokens | plan |
|---|---|---|---|---|
"""
THEME_STYLE = {'tech': 'tech-talking-head', 'aipm': 'aipm-faceless'}


def compact(src: Path, dst: Path, crf: int = 23, width: int | None = None) -> float:
    """Small H.264 copy of a master (copied as-is when it is already <= 4 Mbps); -> duration in seconds."""
    info = media.probe(src, 'format=duration,bit_rate')['format']
    dur, rate = float(info['duration']), int(info.get('bit_rate') or 0)
    if rate and rate <= 4_000_000 and not width:
        shutil.copyfile(src, dst)
    else:
        media.ffmpeg('-i', src, '-c:v', 'libx264', *(['-vf', f'scale={width}:-2'] if width else []), '-preset', 'slow',
                     '-crf', crf, '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709',
                     '-color_trc', 'bt709', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', dst)
    return dur


def publish(name: str, project: Project, crf: int = 23) -> Path:
    from .tokens import tokens_for

    src = OUTPUT / f'{name}.mp4'
    if not src.exists():
        raise ReelError(f'no output/{name}.mp4')
    EXAMPLES.mkdir(exist_ok=True)
    dst, sheet = EXAMPLES / f'{name}.mp4', EXAMPLES / f'{name}.jpg'
    dur = compact(src, dst, crf)
    if not sheet.exists() or sheet.stat().st_mtime < src.stat().st_mtime:
        media.contact_sheet(dst, sheet, every=3, cols=8, width=200)
    plan = load_json(project / 'plan.json') if (project / 'plan.json').exists() else {}
    style = plan.get('preset') or THEME_STYLE.get(plan.get('theme'), plan.get('theme', '-'))
    row = (f'| [{name}.mp4]({name}.mp4) · [sheet]({name}.jpg) | {style} | {dur:.0f} s | {tokens_for(name)} | '
           f'[work/{project.name}](../work/{project.name}/plan.json) |\n')
    text = INDEX.read_text() if INDEX.exists() else HEADER
    pattern = re.compile(rf'^\| \[{re.escape(name)}\.mp4\].*\n', re.M)
    text = pattern.sub(lambda _: row, text) if pattern.search(text) else text + row
    INDEX.write_text(text)
    print(f'example: examples/{name}.mp4 ({dst.stat().st_size / 1e6:.1f} MB, master {src.stat().st_size / 1e6:.0f} MB)'
          f' + {sheet.name}')
    return dst


# --- after-render hooks ----------------------------------------------------------------------------------------------

@dataclass
class Rendered:
    project: Project
    name: str
    outputs: list[Path] = field(default_factory=list)


HOOKS: dict[str, Callable[[Rendered], None]] = {}


def hook(name: str):
    def register(fn: Callable[[Rendered], None]):
        HOOKS[name] = fn
        return fn
    return register


@hook('token-log')
def token_log(r: Rendered) -> None:
    from .tokens import log_project

    log_project(r.project, name=r.name)


@hook('publish-example')
def publish_example(r: Rendered) -> None:
    publish(r.name, r.project)


@hook('git-commit')
def git_commit(r: Rendered) -> None:
    paths = [p for p in ('examples', 'logs', 'samples', 'styles', f'work/{r.project.name}') if (ROOT / p).exists()]
    subprocess.run(['git', 'add', '-A', *paths], cwd=ROOT, check=True)
    paths = [p for p in paths if subprocess.run(['git', 'ls-files', '--', p], cwd=ROOT, capture_output=True, text=True).stdout]
    if not paths:  # `git commit --` without paths would commit everything staged
        print('nothing to commit')
        return
    # only these paths: anything else the user has staged stays out of the reel's commit
    subprocess.run(['git', 'commit', '-q', '-m', f'reel: {r.name}', '--', *paths], cwd=ROOT, check=True)
    print(f'committed: reel: {r.name}')


@hook('git-push')
def git_push(r: Rendered) -> None:
    subprocess.run(['git', 'push', '-q'], cwd=ROOT, check=True)
    print('pushed')


def run_hooks(names: list[str], rendered: Rendered) -> list[str]:
    """Run hooks in order; returns the names that failed."""
    failed = []
    for name in names:
        fn = HOOKS.get(name)
        if not fn:
            print(f'warning: unknown after_render hook {name!r} (known: {", ".join(sorted(HOOKS))})')
            failed.append(name)
            continue
        try:
            fn(rendered)
        except Exception as e:  # noqa: BLE001 - never break a finished render
            print(f'warning: hook {name} failed: {e}')
            traceback.print_exc(limit=1)
            failed.append(name)
    return failed


# --- render ----------------------------------------------------------------------------------------------------------

AUDIO_WHERE = ('sfx', 'music', 'voice', 'assets')


def gate(project: Project, approved: bool) -> None:
    ok, why = storyboard_is_current(project)
    if not ok:
        raise ReelError(f'storyboard {why}: run reel storyboard {project.rel()}, show it to the user and wait for their OK')
    if not approved:
        raise ReelError("full renders need the user's OK on storyboard.jpg - re-run with --approved once they said yes")


def render(project: Project, name: str | None = None, *, approved: bool = False, frames: str | None = None,
           audio_only: bool = False, concurrency: int = 8, studio: Profile | None = None) -> list[Path]:
    studio = studio or load_profile()
    name = name or project.name
    if not (frames or audio_only):
        gate(project, approved)
    edit = compile_project(project, studio).edit
    print(f'built {project.rel("edit.json")}', flush=True)
    errors = [i for i in check(edit, load_catalog()) if i.level == 'error'
              and (not audio_only or i.where.split('.')[0] in AUDIO_WHERE)]
    if errors:
        raise ReelError('cannot render:\n' + '\n'.join(f'  {i}' for i in errors))
    mix(project)

    silent = project / ('partial_video.mp4' if frames else 'render_video.mp4')
    if audio_only and not silent.exists():
        raise ReelError('no previous render_video.mp4 - run without --audio-only first')
    if not audio_only:
        t0 = time.time()
        render_video(project / 'edit.json', silent, frames=frames, concurrency=concurrency)
        print(f'video rendered in {time.time() - t0:.0f}s')

    out_dir = project.dir if frames else OUTPUT
    out_dir.mkdir(exist_ok=True)
    variants = [('mix.wav', 'partial.mp4' if frames else f'{name}.mp4')]
    if edit.get('music') and not frames:
        variants.append(('mix_nomusic.wav', f'{name}_nomusic.mp4'))
    outputs = []
    for wav, mp4 in variants:
        media.ffmpeg('-i', silent, '-i', project / wav, '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac',
                     '-b:a', '256k', '-shortest', '-movflags', '+faststart', out_dir / mp4)
        outputs.append(out_dir / mp4)
        print(f'-> {rel(out_dir / mp4)}', flush=True)
    if frames:
        return outputs
    if project.is_eval:
        print('eval project: no hooks (no examples/ copy, token row or commit) - finish with the QA note; '
              'the user runs reel eval collect')
        return outputs
    run_hooks(studio.after_render, Rendered(project, name, outputs))
    return outputs
