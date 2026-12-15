"""Voice: voiceovers in the creator's cloned voice, their own recordings, and the voice profile behind both.

  VoiceProfile        assets/voice/<name>/: reference clips (ref_*.wav, ref_long.wav) + profile.json + trained model (rvc/)
  make_voiceover()    script -> voice.wav + voice.segments.json + words.json/txt. ZONOS3 speaks each line (best of N
                      takes: speaker similarity x clarity), then the trained voice model (Applio RVC) re-voices it.
                      Script: one line per utterance, "[pause=0.6]" at a line end, "#" comments.
  import_voice()      the creator's own recording -> project voice + words + sentence windows (most natural)
  capture_references(), tune_references()   build / tune the reference clips from clean speech
Private: never upload a voice profile anywhere.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from . import media, prepare
from .studio import VENDOR, VOICES, Project, ReelError, load_json, save_json

# --- voice profile ---------------------------------------------------------------------------------------------------

@dataclass
class VoiceProfile:
    name: str
    data: dict

    @property
    def dir(self) -> Path:
        return VOICES / self.name

    @classmethod
    def load(cls, name: str) -> VoiceProfile:
        path = VOICES / name / 'profile.json'
        if not path.exists():
            raise ReelError(f'no voice profile {name!r} in assets/voice/ - build one with `reel clone voice {name}` '
                            '(or import a clone bundle: reel clone import <tar>)')
        return cls(name, load_json(path))

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        save_json(self.dir / 'profile.json', self.data, newline=False)

    @property
    def reference(self) -> Path:
        return self.dir / self.data['default_reference']

    @property
    def language(self) -> str | None:
        return self.data.get('language')

    @property
    def cfg(self) -> float:
        return self.data.get('cfg', 1.5)

    @property
    def rvc(self) -> dict | None:
        return self.data.get('rvc')


# --- ZONOS3 voice server ---------------------------------------------------------------------------------------------

SERVER = os.environ.get('REEL_ZONOS3_URL', 'http://127.0.0.1:1919')


class Zonos3:
    name = 'zonos3'

    def __init__(self, server: str = SERVER):
        import requests

        self._http = requests
        self.server = server
        self.headers = {'X-TTS-Session-ID': f'reel-{uuid.uuid4().hex[:8]}'}

    def check(self) -> None:
        try:
            self._http.get(f'{self.server}/v2/health', timeout=5).raise_for_status()
        except Exception:  # noqa: BLE001
            raise ReelError('ZONOS3 voice server not running: start it with `reel voice server` '
                            '(first time: make setup)') from None

    def _speaker(self, audio: Path, label: str) -> str:
        b64 = base64.b64encode(Path(audio).read_bytes()).decode()
        r = self._http.post(f'{self.server}/v2/speakers', headers=self.headers, timeout=300,
                            json={'label': label, 'speaker_audio_base64': b64, 'speaker_audio_name': Path(audio).name})
        r.raise_for_status()
        return r.json()['id']

    def register(self, reference: Path) -> str:
        return self._speaker(reference, Path(reference).parent.name)

    def generate(self, text: str, voice_id: str, language: str, seed: int, cfg: float, temperature: float | None = None):
        import soundfile as sf

        body = {'text': text, 'language': language, 'stream': False, 'format': 'wav', 'seed': seed,
                'speaker_embedding_id': voice_id, 'speaker_mode': 'reference', 'speaker_cfg_scale': cfg}
        if temperature is not None:
            body['temperature'] = temperature
        r = self._http.post(f'{self.server}/v2/generate', headers=self.headers, json=body, timeout=600)
        if r.status_code != 200:
            raise RuntimeError(f'{r.status_code}: {r.text[:300]}')
        return sf.read(io.BytesIO(r.content), dtype='float32')

    def embedding(self, audio: Path):
        import numpy as np

        sid = self._speaker(audio, 'take')
        e = self._http.get(f'{self.server}/v2/speakers/{sid}/embedding', headers=self.headers, timeout=60).json()
        v = np.array(e['embedding'], dtype=np.float32)
        return v / np.linalg.norm(v)


# --- trained voice model (Applio RVC) --------------------------------------------------------------------------------

APPLIO = VENDOR / 'applio'  # Applio RVC (MIT): trains the voice model and re-voices audio with it


def applio_python() -> str:
    py = APPLIO / '.venv' / 'bin' / 'python'
    if not py.exists():
        raise ReelError('the voice-model engine (Applio) is not installed - run: make setup (Apple Silicon)')
    return str(py)


def rvc_convert(wav_in: Path, wav_out: Path, model: Path, index: Path, index_rate: float = 0.75, protect: float = 0.33) -> None:
    """Re-voice wav_in with a trained voice model, keeping its timing."""
    subprocess.run([applio_python(), 'core.py', 'infer', '--input-path', str(Path(wav_in).resolve()), '--output-path',
                    str(Path(wav_out).resolve()), '--pth-path', str(model), '--index-path', str(index), '--pitch', '0',
                    '--index-rate', str(index_rate), '--protect', str(protect), '--f0-method', 'rmvpe',
                    '--embedder-model', 'contentvec'], cwd=APPLIO, check=True, capture_output=True)


# --- voiceover -------------------------------------------------------------------------------------------------------

SR = 48000


def parse_script(text: str) -> list[tuple[str, float | None]]:
    lines = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith('#'):
            continue
        m = re.search(r'\[pause=([\d.]+)\]\s*$', ln)
        pause = float(m.group(1)) if m else None
        lines.append((re.sub(r'\[pause=[\d.]+\]\s*$', '', ln).strip(), pause))
    return lines


def to48k_trimmed(audio, sr: int):
    """Engine output -> 48 kHz mono with leading/trailing silence removed."""
    import numpy as np

    raw = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'f32le', '-ar', str(sr), '-ac', '1',
                          '-i', '-', '-af', 'silenceremove=start_periods=1:start_threshold=-45dB,areverse,'
                          'silenceremove=start_periods=1:start_threshold=-45dB,areverse', '-ar', str(SR),
                          '-f', 'f32le', '-'], input=audio.astype(np.float32).tobytes(), capture_output=True,
                         check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def clarity(clip48k, language: str, transcriber) -> float:
    """Mean word confidence of whisper on the take: low = slurred or garbled."""
    import numpy as np

    probs = [w.get('probability', 0) for w in transcriber.words(clip48k[::3].astype(np.float32), language)]
    return float(np.mean(probs)) if probs else 0.0


def best_take(text: str, i: int, speech, voice_id: str, language: str, *, seed: int, cfg: float, temperature,
              best_of: int, ref_emb, tmpdir: Path, transcriber=None):
    """Up to best_of scored takes of one line (empty takes retried with new seeds) -> the best 48 kHz clip."""
    import soundfile as sf

    best = None
    for k in range(best_of * 3):
        if best is not None and k >= best_of:
            break
        audio, sr = speech.generate(text, voice_id, language, seed + i + 1000 * k, cfg, temperature)
        clip = to48k_trimmed(audio, sr)
        if len(clip) < 0.3 * SR:  # the engine sometimes returns an empty take: try another seed
            print(f'    take {k + 1}: empty, retrying', flush=True)
            continue
        if best_of == 1:
            return clip
        take = tmpdir / f'.take_{i}_{k}.wav'
        sf.write(str(take), clip, SR)
        sim = float(speech.embedding(take) @ ref_emb)
        clr = clarity(clip, language, transcriber)
        take.unlink()
        score = 0.6 * sim + 0.4 * clr
        print(f'    take {k + 1}: sim={sim:.3f} clarity={clr:.3f} score={score:.3f}', flush=True)
        if best is None or score > best[0]:
            best = (score, clip)
    if best is None:
        raise ReelError(f'line {i + 1}: every take came back empty - rephrase it or try another --seed')
    return best[1]


def make_voiceover(lines: list[tuple[str, float | None]], out: Path, profile: VoiceProfile, *, language: str,
                   reference: Path | None = None, seed: int = 7, cfg: float | None = None, best_of: int = 1,
                   temperature: float | None = None, gap: float = 0.22, use_model: bool = True, align: bool = True,
                   check: bool = False, speech=None, transcriber: str = 'auto') -> Path:
    import numpy as np
    import soundfile as sf

    if not lines or not lines[0][0]:
        raise ReelError('nothing to say')
    speech = speech or Zonos3()
    speech.check()
    asr = prepare.transcriber(transcriber) if best_of > 1 else None
    ref = reference or profile.reference
    cfg = cfg or profile.cfg
    voice_id = speech.register(ref)
    ref_emb = speech.embedding(ref) if best_of > 1 else None
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    parts, segs, t = [], [], 0.0
    for i, (text, pause) in enumerate(lines):
        clip = best_take(text, i, speech, voice_id, language, seed=seed, cfg=cfg, temperature=temperature,
                         best_of=best_of, ref_emb=ref_emb, tmpdir=out.parent, transcriber=asr)
        segs.append({'i': i, 'text': text, 's': round(t, 3), 'e': round(t + len(clip) / SR, 3)})
        pause_s = gap if pause is None else pause
        parts += [clip, np.zeros(int(pause_s * SR), dtype=np.float32)]
        t += len(clip) / SR + pause_s
        print(f'[{i + 1}/{len(lines)}] {len(clip) / SR:5.2f}s  {text[:70]}', flush=True)
    tmp = out.with_suffix('.raw.wav')
    sf.write(str(tmp), np.concatenate(parts[:-1]), SR)
    rvc = profile.rvc
    if rvc and use_model:  # the trained voice model re-voices the take; timing is kept
        conv = tmp.with_suffix('.rvc.wav')
        rvc_convert(tmp, conv, profile.dir / rvc['model'], profile.dir / rvc['index'], rvc.get('index_rate', 0.75),
                    rvc.get('protect', 0.33))
        conv.replace(tmp)
        print(f"re-voiced with {rvc['model']}")
    media.ffmpeg('-i', tmp, '-af', 'loudnorm=I=-16:TP=-1.5:LRA=9', '-ar', SR, '-ac', '1', '-c:a', 'pcm_s16le', out)
    tmp.unlink()
    out.with_suffix('.segments.json').write_text(json.dumps(segs, ensure_ascii=False, indent=1))
    last_pause = gap if lines[-1][1] is None else lines[-1][1]
    print(f'wrote {out} ({t - last_pause:.1f}s), {out.with_suffix(".segments.json").name}')
    if align:
        print(f'aligned {len(prepare.align(out, language, transcriber))} script words -> {out.parent}/words.txt')
    if check:
        heard = prepare.transcribe(out, language, out_dir=out.parent / f'{out.stem}_check', engine=transcriber,
                                      log=lambda *_: None)
        print('ASR check:', ' '.join(w['w'] for w in heard))
    return out


# --- your own recording ----------------------------------------------------------------------------------------------

def sentences(words: list[dict], pause: float = 0.35, min_len: float = 1.5, max_len: float = 9.0) -> list[dict]:
    """Sentence windows: split at pauses / sentence marks; max_len keeps each lip-sync chunk within GPU memory."""
    segs, cur = [], []
    for w in words:
        if cur:
            gap = w['s'] - cur[-1]['e']
            dur = cur[-1]['e'] - cur[0]['s']
            end_mark = cur[-1]['w'][-1:] in '.?!।'
            if (dur >= min_len and (gap >= pause or end_mark)) or dur >= max_len:
                segs.append(cur)
                cur = []
        cur.append(w)
    if cur:
        segs.append(cur)
    return [{'i': k, 'text': ' '.join(w['w'] for w in s), 's': s[0]['s'], 'e': s[-1]['e']} for k, s in enumerate(segs)]


def import_voice(src, name: str, language: str, prompt: str = '', engine: str = 'auto') -> Project:
    src = Path(src).expanduser().resolve()
    if not src.exists():
        raise ReelError(f'{src} not found')
    project = Project.named(name)
    out = project.dir
    out.mkdir(parents=True, exist_ok=True)
    voice = out / 'voice.wav'
    media.ffmpeg('-i', src, '-vn', '-af', 'highpass=f=70,afftdn=nf=-30,acompressor=threshold=0.125:ratio=2.5:attack=8:'
                 'release=160:makeup=1.4,loudnorm=I=-16:TP=-1.5:LRA=9', '-ar', '48000', '-ac', '1', '-c:a', 'pcm_s16le',
                 voice)
    media.ffmpeg('-i', voice, '-ar', '16000', '-ac', '1', out / 'audio16k.wav')
    words = prepare.transcribe(out / 'audio16k.wav', language, prompt, out_dir=out, engine=engine)
    segs = sentences(words)
    (out / 'voice.segments.json').write_text(json.dumps(segs, ensure_ascii=False, indent=1))
    print(f'{project.rel()}: voice.wav, words.txt, {len(segs)} sentences in voice.segments.json')
    return project


# --- reference clips -------------------------------------------------------------------------------------------------

def clean_audio(src, dst) -> None:
    # gentle: rumble cut + light leveling; no denoise (keeps the timbre natural for cloning)
    media.ffmpeg('-i', src, '-vn', '-ac', '1', '-ar', SR, '-af', 'highpass=f=70,acompressor=threshold=0.1:ratio=2:attack=10:'
                 'release=200', '-c:a', 'pcm_s16le', dst)


def is_boundary(words: list[dict], i: int) -> bool:
    """True if a clip may end after words[i] (sentence punctuation or an audible pause)."""
    if i == len(words) - 1:
        return True
    return words[i]['w'][-1:] in '.,!?।' or words[i + 1]['s'] - words[i]['e'] >= 0.15


def windows(words: list[dict], lo: float = 9.0, hi: float = 16.0):
    starts = [0] + [i + 1 for i in range(len(words) - 1) if is_boundary(words, i)]
    for i in starts:
        for j in range(i, len(words)):
            dur = words[j]['e'] - words[i]['s']
            if dur > hi:
                break
            if dur >= lo and is_boundary(words, j):
                yield words[i]['s'], words[j]['e'], words[i:j + 1]


def clip_score(audio, s: float, e: float, ws: list[dict]) -> float:
    import numpy as np

    seg = audio[int(s * SR):int(e * SR)]
    if len(seg) < SR:
        return -1
    voiced = sum(w['e'] - w['s'] for w in ws) / (e - s)
    conf = float(np.mean([w.get('p', 0.5) for w in ws]))
    frames = seg[: len(seg) // 2400 * 2400].reshape(-1, 2400)
    rms = 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)
    active = rms[rms > rms.max() - 30]
    steadiness = 1.0 - min(1.0, float(np.std(active)) / 12.0)
    clip_pen = 0.3 if np.abs(seg).max() > 0.985 else 0.0
    return round(0.45 * voiced + 0.35 * conf + 0.2 * steadiness - clip_pen, 4)


def loudnorm(src, dst, lufs: int = -20) -> None:
    media.ffmpeg('-i', src, '-af', f'loudnorm=I={lufs}:TP=-2:LRA=7,afade=t=in:d=0.03,areverse,afade=t=in:d=0.08,areverse',
                 '-ar', SR, '-ac', '1', '-c:a', 'pcm_s16le', dst)


def capture_references(name: str, sources: list[str], language: str, clips: int = 6, long_s: float = 45.0,
            engine: str = 'auto') -> VoiceProfile:
    import numpy as np
    import soundfile as sf

    out = VoiceProfile(name, {}).dir
    out.mkdir(parents=True, exist_ok=True)
    cands = []
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        audios = []
        for k, spec in enumerate(sources):
            src, _, wj = spec.partition(':')
            src = Path(src).expanduser()
            wav = td / f'src{k}.wav'
            clean_audio(src, wav)
            audio, _ = sf.read(str(wav), dtype='float32')
            if wj:
                words = json.loads(Path(wj).read_text())
            else:
                a16 = td / f'a16k_{k}.wav'
                media.ffmpeg('-i', src, '-vn', '-ac', '1', '-ar', '16000', a16)
                words = prepare.transcribe(a16, language, out_dir=td / f'words{k}', engine=engine,
                                              log=lambda *_: None)
            audios.append(audio)
            for s, e, ws in windows(words):
                s0, e0 = max(0, s - 0.12), min(len(audio) / SR, e + 0.18)
                cands.append({'src': str(src), 'k': k, 's': round(s0, 3), 'e': round(e0, 3),
                              'text': ' '.join(w['w'] for w in ws), 'score': clip_score(audio, s0, e0, ws)})
        cands.sort(key=lambda c: -c['score'])
        picked = []
        for c in cands:
            if all(c['k'] != p['k'] or c['e'] <= p['s'] or c['s'] >= p['e'] for p in picked):
                picked.append(c)
            if len(picked) >= clips:
                break
        for old in out.glob('ref_*.wav'):
            old.unlink()
        long_parts, long_dur = [], 0.0
        gap = np.zeros(int(0.35 * SR), dtype=np.float32)
        for n, c in enumerate(picked, 1):
            seg = audios[c['k']][int(c['s'] * SR):int(c['e'] * SR)]
            raw = td / f'clip{n}.wav'
            sf.write(str(raw), seg, SR)
            c['file'] = f'ref_{n:02d}.wav'
            loudnorm(raw, out / c['file'])
            if long_dur + (c['e'] - c['s']) <= min(long_s, 59.0):
                long_parts += [seg, gap]
                long_dur += c['e'] - c['s'] + 0.35
        if not long_parts:
            raise ReelError('no clean 9-16 s sentences found - give longer, clearer speech')
        raw = td / 'long.wav'
        sf.write(str(raw), np.concatenate(long_parts[:-1]), SR)
        loudnorm(raw, out / 'ref_long.wav')
    profile = VoiceProfile.load(name) if (out / 'profile.json').exists() else VoiceProfile(name, {})
    for stale in ('cfg', 'tuned_sim'):  # tuned for the previous clips; the trained voice model ("rvc") stays
        profile.data.pop(stale, None)
    profile.data.update({'name': name, 'default_reference': 'ref_long.wav', 'language': language,
                         'note': 'Creator voice for local cloning. Private: never upload to third-party services.',
                         'long_seconds': round(long_dur - 0.35, 2), 'clips': picked})
    profile.save()
    print(f'{len(picked)} clips + ref_long.wav ({long_dur - 0.35:.1f}s) -> {out}')
    for c in picked:
        print(f"  {c['file']} score={c['score']} {c['e'] - c['s']:.1f}s  {Path(c['src']).name}@{c['s']:.1f}")
    return profile


# --- tuning ----------------------------------------------------------------------------------------------------------

TEST_LINES = {
    'hi': ['आज हम बात करेंगे कि AI tools से तुम्हारी job पे क्या असर पड़ेगा।',
           'तीस लाख engineers हर साल निकलते हैं, पर सिर्फ़ कुछ ही top companies में जाते हैं।',
           'इसे save करो, और अगले हफ्ते हम deploy करना सीखेंगे।'],
    'en': ['Today we talk about what AI tools will do to your job.',
           'Millions of engineers graduate every year, but only a few join the top companies.',
           'Save this, and next week we learn how to deploy.'],
}


def tune_references(name: str, real: list[str], script: str | None = None, cfgs=(1.3, 1.5), speech=None):
    import numpy as np
    import soundfile as sf

    profile = VoiceProfile.load(name)
    speech = speech or Zonos3()
    speech.check()
    language = profile.language or 'en'
    lines = ([t for t, _ in parse_script(Path(script).read_text())][:3] if script
             else TEST_LINES.get(language, TEST_LINES['en']))
    target = np.mean([speech.embedding(Path(r)) for r in real], axis=0)
    target /= np.linalg.norm(target)
    tmp = profile.dir / '.tune_take.wav'
    results = []
    for ref in sorted(profile.dir.glob('ref_*.wav')):
        vid = speech.register(ref)
        for cfg in cfgs:
            sims = []
            for i, text in enumerate(lines):
                clip = to48k_trimmed(*speech.generate(text, vid, language, 7 + i, cfg, None))
                if len(clip) < 0.3 * SR:
                    continue
                sf.write(str(tmp), clip, SR)
                sims.append(float(speech.embedding(tmp) @ target))
            score = float(np.mean(sims)) if sims else -1
            results.append((score, ref.name, cfg))
            print(f'{ref.name:14s} cfg={cfg}  sim={score:.3f}', flush=True)
    tmp.unlink(missing_ok=True)
    results.sort(reverse=True)
    best = results[0]
    print(f'best: {best[1]} cfg={best[2]} sim={best[0]:.3f}')
    profile.data.update({'default_reference': best[1], 'cfg': best[2], 'tuned_sim': round(best[0], 3)})
    profile.save()
    return best
