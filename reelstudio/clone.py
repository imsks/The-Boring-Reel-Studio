"""Clone studio: train a local clone of YOUR OWN voice and face from your own footage. Resumable, step by step.

    reel clone init <name> --consent "..."   record the cloned person's consent (every training step needs it)
    reel clone add <name> <files...>          footage -> audio -> Demucs vocals -> voice training set
    reel clone voice <name> [--real a.wav]    reference clips for the speech engine (+ tuning against real takes)
    reel clone train <name> [--epochs 300]    trained voice model (RVC) - re-voices every generated line
    reel clone face <name>                    face library for lip-synced reels (reel face drive / lipsync)
    reel clone status [<name>]                what is done and the next command
    reel clone export / import <tar>          move it between machines (AirDrop/USB - never a cloud drive)

All private, never committed: assets/creator/<name>/ raw/ (videos), wav/, vocals/htdemucs/<id>/, rvc_dataset/,
face_library.json, consent.json; assets/voice/<name>/ ref_*.wav, profile.json, rvc/. One GPU job at a time.
"""
from __future__ import annotations

import getpass
import json
import re
import shutil
import subprocess
import tarfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from . import media, voice
from .studio import ASSETS, CREATORS, ROOT, VENDOR, VOICES, Project, ReelError, load_json, rel, save_json
from .voice import APPLIO, VoiceProfile, applio_python

# --- a clone and its consent -----------------------------------------------------------------------------------------

MIN_CONSENT = 20  # characters: a real sentence, not "yes"


def slug(text: str) -> str:
    return re.sub(r'[^A-Za-z0-9_-]+', '-', text).strip('-')[:60] or 'clip'


@dataclass(frozen=True)
class Clone:
    name: str

    def __post_init__(self):
        if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,40}', self.name):
            raise ReelError(f'clone name {self.name!r}: use lowercase letters, digits, - or _ (e.g. "yourhandle")')

    @property
    def data(self) -> Path:
        return CREATORS / self.name

    @property
    def voice(self) -> Path:
        return VOICES / self.name

    raw = property(lambda self: self.data / 'raw')
    wav = property(lambda self: self.data / 'wav')
    vocals = property(lambda self: self.data / 'vocals')
    dataset = property(lambda self: self.data / 'rvc_dataset')
    face_library = property(lambda self: self.data / 'face_library.json')
    consent_file = property(lambda self: self.data / 'consent.json')

    def vocal_file(self, clip_id: str) -> Path:
        return self.vocals / 'htdemucs' / clip_id / 'vocals.wav'

    def videos(self) -> list[Path]:
        return sorted(self.raw.glob('*.mp4'))

    def consent(self) -> dict | None:
        return load_json(self.consent_file) if self.consent_file.exists() else None

    def require_consent(self) -> None:
        if not self.consent():
            raise ReelError(f'no consent recorded for {self.name!r}. The person being cloned runs:\n'
                            f'  reel clone init {self.name} --consent "I, <full name>, consent to cloning my own voice '
                            f'and face for my reels"\n(docs/RESPONSIBLE_USE.md: only clone yourself, or someone who '
                            f'gave you written consent)')


def init_clone(name: str, statement: str) -> Clone:
    clone = Clone(name)
    if len(statement.strip()) < MIN_CONSENT:
        raise ReelError('--consent needs a full sentence from the person being cloned, e.g. '
                        '"I, Jane Doe, consent to cloning my own voice and face for my reels"')
    clone.data.mkdir(parents=True, exist_ok=True)
    save_json(clone.consent_file, {'name': name, 'statement': statement.strip(), 'recorded_by': getpass.getuser(),
                                       'recorded_at': datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')})
    print(f'consent recorded for {name} -> {rel(clone.consent_file)}')
    return clone


def minutes(files) -> float:
    return sum(media.duration(f) for f in files) / 60


# --- engines (each runs in its own venv under vendor/) ---------------------------------------------------------------

ENGINE_SCRIPTS = Path(__file__).resolve().parent / 'engine_scripts'  # run inside each engine's own venv
LATENTSYNC = VENDOR / 'latentsync'  # LatentSync 1.5 lip-sync (Apache-2.0; InsightFace face detector: non-commercial)
LIPSYNC_VERSIONS = {'1.5': ('configs/unet/stage2.yaml', 'checkpoints/latentsync_unet.pt'),
                    '1.6': ('configs/unet/stage2_512.yaml', 'checkpoints_16/latentsync_unet.pt')}


def latentsync_python() -> str:
    py = LATENTSYNC / '.venv' / 'bin' / 'python'
    if not py.exists():
        raise ReelError('the lip-sync engine (LatentSync) is not installed - run: make setup (Apple Silicon)')
    return str(py)


def separate_vocals(audio: Path, out: Path) -> Path:
    """A mixed track -> its isolated vocals (Demucs htdemucs, in the Applio venv) + no_vocals.wav next to it."""
    out.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([applio_python(), str(ENGINE_SCRIPTS / 'demucs_separate.py'), str(audio), str(out)],
                       capture_output=True, text=True)
    if r.returncode:
        raise ReelError(f'demucs failed: {r.stderr.strip()[-400:]}')
    return out


def applio_train(name: str, dataset: Path, epochs: int, out_dir: Path, fresh: bool = False) -> tuple[Path, Path]:
    """Preprocess + extract once (again with fresh=True after the dataset changed), then train - resuming from the
    last checkpoint (saved every 50 epochs). ~23 s/epoch on Apple GPUs for ~5 min of speech."""
    py, logs = applio_python(), APPLIO / 'logs' / name
    if fresh and (logs / 'filelist.txt').exists():
        (logs / 'filelist.txt').unlink()
    if not (logs / 'filelist.txt').exists():
        subprocess.run([py, 'core.py', 'preprocess', '--model-name', name, '--dataset-path', str(dataset), '--sample-rate',
                        '40000', '--cpu-cores', '8', '--cut-preprocess', 'Automatic', '--chunk-len', '3.0', '--overlap-len',
                        '0.3'], cwd=APPLIO, check=True)
        subprocess.run([py, 'core.py', 'extract', '--model-name', name, '--f0-method', 'rmvpe', '--sample-rate', '40000',
                        '--cpu-cores', '8', '--gpu', '0', '--embedder-model', 'contentvec'], cwd=APPLIO, check=True)
    subprocess.run([py, 'core.py', 'train', '--model-name', name, '--sample-rate', '40000', '--total-epoch', str(epochs),
                    '--batch-size', '8', '--save-every-epoch', '50', '--save-every-weights', '--gpu', '0', '--vocoder',
                    'HiFi-GAN', '--index-algorithm', 'Auto'], cwd=APPLIO, check=True)
    subprocess.run([py, 'core.py', 'index', '--model-name', name, '--index-algorithm', 'Auto'], cwd=APPLIO, check=True)
    return applio_export(name, out_dir)


def applio_export(name: str, out_dir: Path, checkpoint: str | None = None) -> tuple[Path, Path]:
    """Small model from a training checkpoint (default: the latest G_<step>.pth) + the index -> out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([applio_python(), str(ENGINE_SCRIPTS / 'rvc_export.py'), name, str(out_dir), *([checkpoint] if checkpoint else [])],
                       cwd=APPLIO, check=True, capture_output=True, text=True)
    model = Path(r.stdout.strip().splitlines()[-1])
    indexes = sorted((APPLIO / 'logs' / name).glob('*.index'))
    if not indexes:
        raise ReelError(f'no index in vendor/applio/logs/{name}/ - training did not finish')
    shutil.copyfile(indexes[-1], out_dir / f'{name}.index')
    return model, out_dir / f'{name}.index'


def latentsync_clip(video: Path, audio: Path, out: Path, version: str = '1.5') -> None:
    """Re-animate the mouth in `video` to speak `audio` (log next to `out`)."""
    if version not in LIPSYNC_VERSIONS:
        raise ReelError(f'LatentSync version {version} unknown (1.5, or 1.6 with > 48 GB of memory)')
    cfg, ckpt = LIPSYNC_VERSIONS[version]
    if not (LATENTSYNC / ckpt).exists():
        raise ReelError(f'LatentSync {version} weights missing ({ckpt}) - setup installs 1.5')
    with open(out.with_suffix('.log'), 'w') as log:
        subprocess.run([latentsync_python(), '-m', 'scripts.inference', '--unet_config_path', cfg, '--inference_ckpt_path', ckpt,
                        '--inference_steps', '20', '--guidance_scale', '1.5', '--enable_deepcache', '--video_path', str(video),
                        '--audio_path', str(audio), '--video_out_path', str(out)], cwd=LATENTSYNC, check=True, stdout=log,
                       stderr=subprocess.STDOUT)


def scan_faces(videos: list[Path], vocals_dir: Path, out: Path, min_s: float = 1.5, min_score: float = 0.8) -> None:
    """Index clean talking-face stretches of `videos` into a face library JSON (InsightFace, in the LatentSync venv)."""
    subprocess.run([latentsync_python(), str(ENGINE_SCRIPTS / 'face_scan.py'), '--root', str(ROOT), '--vocals', str(vocals_dir),
                    '--out', str(out), '--min', str(min_s), '--score', str(min_score), *map(str, videos)],
                   cwd=LATENTSYNC, check=True)


# --- training data ---------------------------------------------------------------------------------------------------

VIDEO = {'.mp4', '.mov', '.m4v', '.mkv', '.webm'}
AUDIO = {'.wav', '.m4a', '.mp3', '.aac', '.flac', '.ogg'}
SRC_W, SRC_H = 720, 1280  # every clone video is normalised to this frame: face boxes and crops assume it


def add_footage(clone: Clone, files: list[str]) -> list[str]:
    """Each file: video -> raw/<id>.mp4 (face library source); audio -> wav/ -> vocals -> rvc_dataset/<id>.wav.
    Already processed clips are skipped, so it is safe to re-run after adding more footage."""
    clone.require_consent()
    added = []
    for f in files:
        src = Path(f).expanduser().resolve()
        ext = src.suffix.lower()
        if not src.exists() or ext not in VIDEO | AUDIO:
            raise ReelError(f'{f}: not a video/audio file ({", ".join(sorted(VIDEO | AUDIO))})')
        cid = slug(src.stem)
        if ext in VIDEO:
            clone.raw.mkdir(parents=True, exist_ok=True)
            raw = clone.raw / f'{cid}.mp4'
            if not raw.exists():
                media.ffmpeg('-i', src, '-vf', f'scale={SRC_W}:{SRC_H}:force_original_aspect_ratio=increase,'
                             f'crop={SRC_W}:{SRC_H},setsar=1', '-c:v', 'libx264', '-crf', '16', '-pix_fmt', 'yuv420p',
                             '-c:a', 'aac', '-b:a', '192k', raw)
        wav = clone.wav / f'{cid}.wav'
        if not wav.exists():
            clone.wav.mkdir(parents=True, exist_ok=True)
            media.ffmpeg('-i', src, '-vn', '-ac', '2', '-ar', '44100', '-c:a', 'pcm_s16le', wav)
        vocals = clone.vocal_file(cid)
        if not vocals.exists():
            print(f'{cid}: separating vocals ({media.duration(wav):.0f}s of audio)...', flush=True)
            separate_vocals(wav, vocals)
        ds = clone.dataset / f'{cid}.wav'
        if not ds.exists():
            clone.dataset.mkdir(parents=True, exist_ok=True)
            media.ffmpeg('-i', vocals, '-ac', '1', '-ar', '48000', '-af', 'highpass=f=70,loudnorm=I=-18:TP=-2:LRA=11',
                         '-c:a', 'pcm_s16le', ds)
        added.append(cid)
        print(f'{cid}: {"video + " if ext in VIDEO else ""}vocals -> {rel(ds)}', flush=True)
    return added


def add_recording(clone: Clone, voice_wav: Path, clip_id: str) -> Path:
    """A clean voice-only take (e.g. from `reel voice import`) goes straight into the training set."""
    clone.require_consent()
    clone.dataset.mkdir(parents=True, exist_ok=True)
    dst = clone.dataset / f'{slug(clip_id)}.wav'
    shutil.copyfile(voice_wav, dst)
    print(f'added to {rel(dst)} - retrain: reel clone train {clone.name} --fresh')
    return dst


# --- voice -----------------------------------------------------------------------------------------------------------

def build_references(clone: Clone, language: str, real: list[str] | None = None, engine: str = 'auto') -> VoiceProfile:
    """ref_*.wav + ref_long.wav from the clone's clean vocals; with real takes, also tune reference + CFG."""
    clone.require_consent()
    sources = [str(p) for p in sorted(clone.vocals.glob('htdemucs/*/vocals.wav'))]
    if not sources:
        raise ReelError(f'no vocals yet - first: reel clone add {clone.name} <your videos>')
    profile = voice.capture_references(clone.name, sources, language, engine=engine)
    if real:
        voice.tune_references(clone.name, real)
    return profile


def train_voice(clone: Clone, epochs: int = 300, fresh: bool = False) -> VoiceProfile:
    clone.require_consent()
    if not list(clone.dataset.glob('*.wav')):
        raise ReelError(f'no training set yet - first: reel clone add {clone.name} <your videos>')
    model, index = applio_train(clone.name, clone.dataset, epochs, clone.voice / 'rvc', fresh=fresh)
    return record_model(clone, model, index)


def record_model(clone: Clone, model, index) -> VoiceProfile:
    profile = VoiceProfile.load(clone.name) if (clone.voice / 'profile.json').exists() else VoiceProfile(clone.name, {})
    profile.data['rvc'] = {'model': f'rvc/{model.name}', 'index': f'rvc/{index.name}', 'index_rate': 0.75,
                           'protect': 0.33}
    profile.save()
    print(f'voice model {rel(model)} recorded in {rel(clone.voice / "profile.json")}')
    return profile


# --- face ------------------------------------------------------------------------------------------------------------

FPS = 25


def build_face_library(clone: Clone, min_s: float = 1.5, min_score: float = 0.8) -> Path:
    clone.require_consent()
    videos = clone.videos()
    if not videos:
        raise ReelError(f'no videos in {rel(clone.raw)} - first: reel clone add {clone.name} <your videos>')
    scan_faces(videos, clone.vocals, clone.face_library, min_s, min_score)
    return clone.face_library


def crop_for(box, aspect: float, zoom: float, eye_at: float) -> list[int]:
    x1, y1, x2, y2 = box
    w = min(zoom * (x2 - x1), SRC_W)
    h = min(w / aspect, SRC_H)
    w = h * aspect
    cx, eye = (x1 + x2) / 2, y1 + 0.4 * (y2 - y1)
    left = min(max(cx - w / 2, 0), SRC_W - w)
    top = min(max(eye - eye_at * h, 0), SRC_H - h)
    return [int(round(v / 2) * 2) for v in (w, h, left, top)]


def assign_footage(pool: list[dict], frames: list[int], line_rms: list[float]) -> dict[int, list]:
    """Liveliest footage for the loudest lines; long segments are consumed piece by piece so nothing repeats while
    fresh footage is left. -> {sentence index: [(segment with start offset, frames), ...]}"""
    pool = sorted(pool, key=lambda x: -x['rms'])
    left_f = [int(c['dur'] * FPS) for c in pool]
    off_f = [0] * len(pool)
    plan = {}
    for i in sorted(range(len(frames)), key=lambda i: -line_rms[i]):
        need, parts = frames[i], []
        while need > 0:
            if max(left_f) <= 0:  # out of fresh footage: start reusing
                left_f = [int(c['dur'] * FPS) for c in pool]
                off_f = [0] * len(pool)
            fit = [j for j in range(len(pool)) if left_f[j] >= need]
            j = fit[0] if fit else max(range(len(pool)), key=lambda j: left_f[j])
            take = min(need, left_f[j])
            parts.append((dict(pool[j], s=round(pool[j]['s'] + off_f[j] / FPS, 2)), take))
            off_f[j] += take
            left_f[j] -= take
            need -= take
        plan[i] = parts
    return plan


def face_drive(project: Project, name: str, size: str = '768x752', zoom: float = 1.6, eye: float = 0.4,
          only: str | None = None, exclude: list[str] | None = None) -> Path:
    """Sentence windows of voice.segments.json -> drive/NN.mp4 (25 fps, exact frames) + NN.wav + drive/sheet.jpg."""
    import numpy as np
    import soundfile as sf

    clone = Clone(name)
    if not clone.face_library.exists():
        raise ReelError(f'no face library for {name} - build it: reel clone face {name}')
    out_w, out_h = map(int, size.split('x'))
    lib = load_json(clone.face_library)
    if only:
        lib = [x for x in lib if Path(x['src']).stem == only]
    lib = [x for x in lib if f"{Path(x['src']).stem}@{x['s']:.1f}" not in (exclude or [])]
    if not lib:
        raise ReelError('no face segments left after --only/--exclude')
    segs = json.loads((project / 'voice.segments.json').read_text())
    voice, sr = sf.read(str(project / 'voice.wav'), dtype='float32')
    total = len(voice) / sr
    starts = [0.0] + [s['s'] for s in segs[1:]]
    ends = starts[1:] + [total]
    frames = [round(e * FPS) - round(s * FPS) for s, e in zip(starts, ends)]
    line_rms = [float(np.sqrt(np.mean(voice[int(s['s'] * sr):int(s['e'] * sr)] ** 2))) for s in segs]
    plan = assign_footage(lib, frames, line_rms)

    out = project / 'drive'
    out.mkdir(exist_ok=True)
    aspect = out_w / out_h
    for i in range(len(segs)):
        pieces = []
        for k, (c, n) in enumerate(plan[i]):
            w, h, left, top = crop_for(c['box'], aspect, zoom, eye)
            piece = out / f'.{i:02d}_{k}.mp4'
            media.ffmpeg('-ss', c['s'], '-i', ROOT / c['src'], '-an', '-vf',
                         f'fps={FPS},crop={w}:{h}:{left}:{top},scale={out_w}:{out_h}:flags=lanczos', '-frames:v', n,
                         '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', piece)
            pieces.append(piece)
        lst = out / f'.{i:02d}.txt'
        lst.write_text(''.join(f"file '{p.name}'\n" for p in pieces))
        media.ffmpeg('-f', 'concat', '-safe', '0', '-i', lst, '-frames:v', frames[i], '-c:v', 'libx264', '-crf', '14',
                     '-pix_fmt', 'yuv420p', out / f'{i:02d}.mp4')
        for p in pieces:
            p.unlink()
        lst.unlink()
        media.ffmpeg('-ss', f'{starts[i]:.3f}', '-t', f'{frames[i] / FPS:.3f}', '-i', project / 'voice.wav', '-ac', '1',
                     '-ar', '16000', out / f'{i:02d}.wav')
        print(f'{i:02d}: {frames[i] / FPS:5.2f}s <- ' + ' + '.join(f"{Path(c['src']).stem}@{c['s']:.1f}" for c, _ in plan[i]),
              flush=True)
    clips = sorted(out.glob('[0-9][0-9].mp4'))
    media.ffmpeg(*sum([['-i', str(c)] for c in clips], []), '-filter_complex',
                 ''.join(f'[{k}:v]trim=end_frame=1,scale=200:-2[v{k}];' for k in range(len(clips)))
                 + ''.join(f'[v{k}]' for k in range(len(clips))) + f'hstack={len(clips)}', '-frames:v', '1',
                 out / 'sheet.jpg')
    (out / 'frames.json').write_text(json.dumps(frames))
    print(f'{len(clips)} driving clips, {sum(frames) / FPS:.2f}s -> {rel(out)} (check drive/sheet.jpg)')
    return out


def face_lipsync(project: Project, version: str = '1.5') -> Path:
    """Lip-sync every driving clip (resumable: finished NN_ls.mp4 are kept), trim each to its exact frame count
    (LatentSync pads a few frames; untrimmed, lips drift ~0.1 s per sentence) and join -> face_lipsync.mp4."""
    d = project / 'drive'
    if not (d / 'frames.json').exists():
        raise ReelError(f'no driving clips - first: reel face drive {project.rel()}')
    for v in sorted(d.glob('[0-9][0-9].mp4')):
        done = v.with_name(f'{v.stem}_ls.mp4')
        if done.exists() and done.stat().st_size:
            continue
        latentsync_clip(v, v.with_suffix('.wav'), done, version)
        print(f'{v.stem} done', flush=True)
    frames = json.loads((d / 'frames.json').read_text())
    parts = []
    for i, n in enumerate(frames):
        cut = d / f'{i:02d}_cut.mp4'
        media.ffmpeg('-i', d / f'{i:02d}_ls.mp4', '-an', '-frames:v', n, '-c:v', 'libx264', '-crf', '14', '-pix_fmt',
                     'yuv420p', cut)
        parts.append(cut)
    (d / 'join.txt').write_text(''.join(f"file '{x.name}'\n" for x in parts))
    out = project / 'face_lipsync.mp4'
    media.ffmpeg('-f', 'concat', '-safe', '0', '-i', d / 'join.txt', '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p',
                 out)
    print(f'{rel(out)}: {sum(frames)} frames ({sum(frames) / FPS:.2f}s)')
    return out


# --- moving a clone between machines ---------------------------------------------------------------------------------

def export_bundle(clone: Clone, dest: Path | None = None) -> Path:
    if not clone.voice.exists() and not clone.data.exists():
        raise ReelError(f'nothing to export for {clone.name}')
    out = dest or Path.home() / 'Documents' / f'{clone.name}-clone-{datetime.now():%Y%m%d}.tar'

    def keep(info: tarfile.TarInfo):
        parts = Path(info.name).parts
        skip = parts[:3] == ('creator', clone.name, 'wav') or info.name.endswith('/no_vocals.wav')
        return None if skip else info

    with tarfile.open(out, 'w') as tar:
        for sub in (f'voice/{clone.name}', f'creator/{clone.name}'):
            if (ASSETS / sub).exists():
                tar.add(ASSETS / sub, arcname=sub, filter=keep)
    print(f'{out} ({out.stat().st_size / 1e6:.0f} MB) - move it by AirDrop/USB, then: reel clone import <tar>')
    return out


def import_bundle(bundle: Path) -> list[str]:
    bundle = Path(bundle).expanduser()
    if not bundle.exists():
        raise ReelError(f'{bundle} not found')
    with tarfile.open(bundle) as tar:
        names = tar.getnames()
        if not names or any(not (n.startswith('voice/') or n.startswith('creator/')) for n in names):
            raise ReelError(f'{bundle.name} is not a clone bundle (expected voice/<name>/ and creator/<name>/)')
        tar.extractall(ASSETS, filter='data')
    clones = sorted({Path(n).parts[1] for n in names if len(Path(n).parts) > 1})
    print(f'imported {", ".join(clones)} into assets/voice and assets/creator')
    return clones


# --- status ----------------------------------------------------------------------------------------------------------

@dataclass
class Step:
    name: str
    done: bool
    detail: str
    next: str


def steps(clone: Clone) -> list[Step]:
    n = clone.name
    consent = clone.consent()
    wavs, vocals = sorted(clone.wav.glob('*.wav')), sorted(clone.vocals.glob('htdemucs/*/vocals.wav'))
    dataset = sorted(clone.dataset.glob('*.wav'))
    ds_min = minutes(dataset) if dataset else 0.0
    profile = load_json(clone.voice / 'profile.json') if (clone.voice / 'profile.json').exists() else {}
    model = (profile.get('rvc') or {}).get('model')
    lib = load_json(clone.face_library) if clone.face_library.exists() else []
    return [
        Step('consent', bool(consent), f'recorded {consent["recorded_at"]}' if consent else 'not recorded',
             f'reel clone init {n} --consent "I, <full name>, consent to cloning my own voice and face for my reels"'),
        Step('footage', bool(wavs), f'{len(wavs)} clip(s), {len(clone.videos())} with video',
             f'reel clone add {n} <your videos or recordings>'),
        Step('vocals', bool(vocals) and len(vocals) >= len(wavs), f'{len(vocals)}/{len(wavs)} separated',
             f'reel clone add {n} <same files> (resumes)'),
        Step('training set', ds_min >= 5, f'{ds_min:.1f} min of speech (5+ needed, 10-15 sounds clearly better)',
             f'reel clone add {n} <more clean speech>'),
        Step('voice references', bool(profile.get('default_reference')),
             f'{profile.get("default_reference")} (cfg {profile.get("cfg", "-")})' if profile.get('default_reference')
             else 'none', f'reel clone voice {n}'),
        Step('voice model', bool(model) and (clone.voice / model).exists(), model or 'not trained',
             f'reel clone train {n} --epochs 300   (~2 h on Apple Silicon; resumable)'),
        Step('face library', bool(lib), f'{len(lib)} segments, {sum(x["dur"] for x in lib):.0f}s' if lib else 'none',
             f'reel clone face {n}'),
    ]


def status_report(clone: Clone) -> str:
    rows = steps(clone)
    lines = [f'clone {clone.name} ({rel(clone.data)}, {rel(clone.voice)})']
    lines += [f'  {"✓" if s.done else "·"} {s.name:<17} {s.detail}' for s in rows]
    todo = next((s for s in rows if not s.done), None)
    lines.append(f'next: {todo.next}' if todo else 'ready: voiceovers use the model; reel face drive/lipsync use the face')
    return '\n'.join(lines)


def all_clones() -> list[str]:
    names = {p.name for base in (CREATORS, VOICES) if base.exists() for p in base.iterdir() if p.is_dir()}
    return sorted(names)
