"""Everything before the plan: a raw video becomes a project (proxy video, clean voice, transcript, contact sheet).

  start      = prepare + transcribe + contact sheet, in one call
  prepare    raw video -> work/<name>/ video.mp4 (1080x1920, CFR, BT.709), voice.wav (-16 LUFS), audio16k.wav, meta.json;
             tighten=S cuts pauses longer than S s (raw takes); keep="A-B,C-D" keeps only those source ranges (best takes)
  transcribe words.json [{"i","w","s","e","p"}] + words.txt ("[i0-i1] s-e | word(i) ...", what the agent reads).
             Audio is cut at silences into <= 12 s pieces: whisper's 30 s windows drop or *translate* code-mixed
             speech. For Hindi give the vocabulary hint in Devanagari (a Latin hint makes whisper translate).
  align      word timings for a voiceover whose script is known: words from the script, timing from whisper
             (each line decoded alone, WITHOUT a prompt - a prompt that contains the line makes whisper skip it)
Two speech-to-text engines: mlx-whisper (Apple Silicon GPU) and faster-whisper (CPU/CUDA, Linux/Windows).
"""
from __future__ import annotations

import importlib.util
import json
import os
import platform
import sys
from pathlib import Path

from . import media
from .studio import ASSETS, Profile, Project, ReelError, load_profile, rel

# --- prepare a raw video ---------------------------------------------------------------------------------------------

def keep_segments(src, start: float, end: float, thresh_s: float, noise_db: int = -35) -> list[tuple[float, float]]:
    st, en = media.silencedetect(src, noise_db, thresh_s, start, end)
    st, en = [x + start for x in st], [x + start for x in en]
    keep, cur = [], start
    for a, b in zip(st, en):
        if a - cur > 0.05:
            keep.append((cur, a + 0.12))
        cur = max(cur, b - 0.12)
    if end - cur > 0.05:
        keep.append((cur, end))
    return [(round(a, 3), round(b, 3)) for a, b in keep]


def parse_ranges(keep: str) -> list[tuple[float, float]]:
    try:
        return [tuple(float(v) for v in r.split('-')) for r in keep.split(',')]
    except ValueError:
        raise ReelError(f'--keep expects ranges like "0-37.4,52.1-55.3", got {keep!r}') from None


def prepare(src, name: str, fps: int = 30, start: float = 0.0, end: float = 0.0, tighten: float = 0.0,
            keep: str = '', crf: int = 14) -> Project:
    src = Path(src).expanduser().resolve()
    if not src.exists():
        raise ReelError(f'{src} not found')
    project = Project.named(name)
    out = project.dir
    out.mkdir(parents=True, exist_ok=True)
    info = media.probe(src, 'format=duration:stream=width,height,color_range,codec_type')
    total = float(info['format']['duration'])
    end = end or total
    v = next((s for s in info['streams'] if s['codec_type'] == 'video'), None)
    if v is None:
        raise ReelError(f'{src.name} has no video stream (for a voice recording use: reel voice import)')
    full_range = v.get('color_range') == 'pc'

    scale = (f"scale=1080:1920:force_original_aspect_ratio=increase:in_range={'full' if full_range else 'limited'}"
             ":out_range=limited:out_color_matrix=bt709,crop=1080:1920")
    ranges = parse_ranges(keep) if keep else [(start, end)]
    if tighten > 0 or keep:
        segs = [g for s, e in ranges for g in (keep_segments(src, s, e, tighten) if tighten > 0 else [(s, e)])]
        expr = '+'.join(f'between(t,{s},{e})' for s, e in segs)
        vf = f"select='{expr}',setpts=N/FRAME_RATE/TB,{scale},fps={fps},format=yuv420p"
        af = f"aselect='{expr}',asetpts=N/SR/TB"
        trim = []
    else:
        segs = [(start, end)]
        vf = f'{scale},fps={fps},format=yuv420p'
        af = 'anull'
        trim = ['-ss', str(start), '-to', str(end)]

    color = ['-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv']
    media.ffmpeg(*trim, '-i', src, '-vf', vf, '-an', '-c:v', 'libx264', '-preset', 'fast', '-crf', crf, '-g', fps,
                 '-pix_fmt', 'yuv420p', *color, '-movflags', '+faststart', out / 'video.mp4')
    media.ffmpeg(*trim, '-i', src, '-vn', '-af', f'{af},highpass=f=70,acompressor=threshold=0.125:ratio=2.5:attack=8:'
                 'release=160:makeup=1.4,loudnorm=I=-16:TP=-1.5:LRA=9', '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le',
                 out / 'voice.wav')
    media.ffmpeg('-i', out / 'voice.wav', '-ar', '16000', '-ac', '1', out / 'audio16k.wav')
    dur = media.duration(out / 'video.mp4')
    meta = {'source': rel(src), 'duration': round(dur, 3), 'fps': fps, 'cuts': segs if tighten > 0 or keep else []}
    (out / 'meta.json').write_text(json.dumps(meta, indent=1))
    removed = sum(e - s for s, e in ranges) - dur
    note = [f'{len(ranges)} kept ranges'] if keep else []
    note += [f'tightened, removed {removed:.2f}s'] if tighten else []
    print(f'{project.rel()}: video.mp4 {dur:.2f}s @ {fps}fps' + (f' ({", ".join(note)})' if note else '')
          + ', voice.wav, audio16k.wav, meta.json', flush=True)
    return project


# --- speech-to-text engines ------------------------------------------------------------------------------------------

MLX_MODEL = 'mlx-community/whisper-large-v3-turbo'


class MlxWhisper:
    name = 'mlx-whisper'

    def __init__(self, model: str = MLX_MODEL):
        os.environ.setdefault('HF_HOME', str(ASSETS / 'models' / 'hf'))
        import mlx_whisper

        self._mlx = mlx_whisper
        self.model = model

    def words(self, audio, language: str, prompt: str | None = None, temperature=None) -> list[dict]:
        extra = {} if temperature is None else {'temperature': temperature}
        res = self._mlx.transcribe(audio, path_or_hf_repo=self.model, language=language, word_timestamps=True,
                                   initial_prompt=prompt or None, condition_on_previous_text=False, **extra)
        return [w for seg in res['segments'] for w in seg.get('words', [])]


FASTER_MODEL = 'large-v3-turbo'  # REEL_WHISPER_MODEL=small on slow CPUs


class FasterWhisper:
    name = 'faster-whisper'

    def __init__(self, model: str | None = None):
        from faster_whisper import WhisperModel

        self.model = model or os.environ.get('REEL_WHISPER_MODEL') or FASTER_MODEL
        self._m = WhisperModel(self.model, device='auto', compute_type='default',
                               download_root=str(ASSETS / 'models' / 'ct2'))

    def words(self, audio, language: str, prompt: str | None = None, temperature=None) -> list[dict]:
        extra = {} if temperature is None else {'temperature': list(temperature)}
        segments, _ = self._m.transcribe(audio, language=language, word_timestamps=True, initial_prompt=prompt or None,
                                         condition_on_previous_text=False, vad_filter=False, **extra)
        return [{'word': w.word, 'start': w.start, 'end': w.end, 'probability': w.probability}
                for s in segments for w in (s.words or [])]


TRANSCRIBERS = {'mlx-whisper': MlxWhisper, 'faster-whisper': FasterWhisper}
_loaded: dict = {}


def pick_transcriber_name(name: str = 'auto') -> str:
    """auto = mlx-whisper on Apple Silicon, faster-whisper anywhere else (whichever is installed)."""
    if name != 'auto':
        if name not in TRANSCRIBERS:
            raise ReelError(f'unknown transcriber {name!r} (one of {", ".join(TRANSCRIBERS)})')
        return name
    apple = sys.platform == 'darwin' and platform.machine() == 'arm64'
    if apple and importlib.util.find_spec('mlx_whisper'):
        return 'mlx-whisper'
    if importlib.util.find_spec('faster_whisper'):
        return 'faster-whisper'
    raise ReelError('no transcription engine installed - run: make setup')


def transcriber(name: str = 'auto'):
    """The speech-to-text engine (loaded once per process). Any object with .name and .words(...) works in its place."""
    name = pick_transcriber_name(name)
    if name not in _loaded:
        _loaded[name] = TRANSCRIBERS[name]()
    return _loaded[name]


# --- transcribe ------------------------------------------------------------------------------------------------------

SR = 16000


def plan_chunks(total: float, silences: list[tuple[float, float]], max_len: float) -> list[tuple[float, float]]:
    """Cut points at the middle of the latest silence that keeps each piece <= max_len (and >= 3 s)."""
    cuts, start = [], 0.0
    mids = [(a + b) / 2 for a, b in silences if a > 0.5 and b < total - 0.5]
    while total - start > max_len:
        cands = [m for m in mids if start + 3 < m <= start + max_len]
        cut = max(cands) if cands else start + max_len
        cuts.append((start, cut))
        start = cut
    cuts.append((start, total))
    return cuts


def words_txt_line(words: list[dict], i0: int) -> str:
    seg = ' '.join(f"{x['w']}({x['i']})" for x in words[i0:])
    return f"[{i0}-{len(words) - 1}] {words[i0]['s']:.2f}-{words[-1]['e']:.2f} | {seg}"


def transcribe(audio_path, language: str, prompt: str = '', out_dir=None, chunk: float = 12.0,
               engine: str = 'auto', log=print) -> list[dict]:
    out = Path(out_dir or Path(audio_path).parent)
    asr = engine if hasattr(engine, 'words') else transcriber(engine)
    audio = media.decode(audio_path, SR)
    total = len(audio) / SR
    starts, ends = media.silencedetect(audio_path, -32, 0.25)
    chunks = plan_chunks(total, list(zip(starts, ends)), chunk)
    words, lines = [], []
    for c0, c1 in chunks:
        piece = audio[int(c0 * SR):int(c1 * SR)]
        i0 = len(words)
        for w in asr.words(piece, language, prompt or None, temperature=(0.0, 0.2, 0.4)):
            txt = w['word'].strip()
            if txt:
                words.append({'i': len(words), 'w': txt, 's': round(c0 + w['start'], 3),
                              'e': round(c0 + w['end'], 3), 'p': round(w.get('probability', 0), 3)})
        if len(words) > i0:
            lines.append(words_txt_line(words, i0))
        log(f'chunk {c0:6.2f}-{c1:6.2f}s: {len(words) - i0} words')
    out.mkdir(parents=True, exist_ok=True)
    (out / 'words.json').write_text(json.dumps(words, ensure_ascii=False, indent=0))
    (out / 'words.txt').write_text('\n'.join(lines) + '\n')
    log(f'{len(words)} words in {len(chunks)} chunks ({total:.1f}s, {asr.name}) -> {out}/words.json, words.txt')
    return words


# --- align a known script --------------------------------------------------------------------------------------------


def align(wav, language: str, engine: str = 'auto') -> list[dict]:
    wav = Path(wav)
    segs = json.loads(wav.with_suffix('.segments.json').read_text())
    asr = engine if hasattr(engine, 'words') else transcriber(engine)
    audio = media.decode(wav, SR)
    words, lines = [], []
    for seg in segs:
        s, e = seg['s'], seg['e']
        script = seg['text'].split()
        piece = audio[int(s * SR):int(e * SR) + int(0.1 * SR)]
        heard = [w for w in asr.words(piece, language) if w['word'].strip()]
        if len(heard) == len(script):
            times = [(s + w['start'], min(e, s + w['end'])) for w in heard]
            how = '1:1'
        else:
            a0 = s + (heard[0]['start'] if heard else 0.0)
            a1 = min(e, s + heard[-1]['end']) if heard else e
            weights = [max(2, len(x)) for x in script]
            tot, acc, times = sum(weights), a0, []
            for wt in weights:
                d = (a1 - a0) * wt / tot
                times.append((acc, acc + d))
                acc += d
            how = f'spread ({len(heard)} asr vs {len(script)} script words)'
        i0 = len(words)
        for txt, (ws, we) in zip(script, times):
            words.append({'i': len(words), 'w': txt, 's': round(ws, 3), 'e': round(we, 3)})
        lines.append(f"[{i0}-{len(words) - 1}] {words[i0]['s']:.2f}-{words[-1]['e']:.2f} | "
                     + ' '.join(f"{x['w']}({x['i']})" for x in words[i0:]) + f'    # timing: {how}')
    (wav.parent / 'words.json').write_text(json.dumps(words, ensure_ascii=False, indent=0))
    (wav.parent / 'words.txt').write_text('\n'.join(lines) + '\n')
    return words


# --- start = prepare + transcribe + sheet ----------------------------------------------------------------------------

def same_timeline(a: dict, b: dict) -> bool:
    """Two meta.json describe the same timeline (word timings stay valid), whichever machine made the proxy."""
    return (a.get('source') == b.get('source') and a.get('fps') == b.get('fps') and a.get('cuts') == b.get('cuts')
            and abs((a.get('duration') or 0) - (b.get('duration') or 0)) < 0.05)


def start(src, name: str, studio: Profile | None = None, language: str | None = None, prompt: str | None = None,
          engine: str | None = None, sheet: bool = True, **prepare_args) -> Project:
    """prepare + transcribe + contact sheet: everything the agent needs before writing captions and the plan."""
    studio = studio or load_profile()
    old = Project.named(name)
    old = old.meta() if (old / 'words.json').exists() else None
    project = prepare(src, name, **prepare_args)
    if old and same_timeline(old, project.meta()) and prompt is None and language is None and engine is None:
        print(f'kept {project.rel("words.txt")}: same video and timeline as before (reel transcribe redoes it)', flush=True)
    else:
        transcribe(project / 'audio16k.wav', language or studio.language,
                   studio.vocabulary if prompt is None else prompt, engine=engine or studio.transcriber)
    if sheet:
        n, size = media.contact_sheet(project / 'video.mp4', project / 'sheet.jpg', every=4, cols=9, width=180)
        print(f'{project.rel("sheet.jpg")} ({n} frames): view it once to find the face band', flush=True)
    print(f'next: read {project.rel("words.txt")}, write captions.txt + plan.json, then reel storyboard {project.rel()}')
    return project
