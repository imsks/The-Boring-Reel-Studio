#!/usr/bin/env python3
"""Generate voiceover in the creator's cloned voice with the local ZONOS3 server (tools/voice_server.sh).

  .venv/bin/python tools/voiceover.py "तीस लाख engineers हर साल निकलते हैं।" -o work/x/vo.wav
  .venv/bin/python tools/voiceover.py --script work/x/script.txt -o work/x/vo.wav --check

Script file: one utterance per line (keep lines to 1-2 sentences). Optional trailing "[pause=0.6]" sets the silence
after that line (default --gap). Lines starting with # are ignored.
Writing tips for Hinglish: Hindi in Devanagari + English terms in Latin script ("deploy करो Vercel पे") sounds most
natural; write numbers as spoken words in Devanagari ("तीस लाख") when the exact phrasing matters.

Outputs: the wav (48 kHz mono, -16 LUFS), <out>.segments.json [{"i","text","s","e"}], and words.json/words.txt in the
same folder (script words + timings via tools/align_vo.py) - ready for captions.txt and plan.json "@index" cues.
--best-of N generates N takes per line and keeps the best (speaker similarity to the reference x ASR clarity).
--check re-transcribes the result with whisper and prints it (intelligibility QA).
Defaults (tuned on this voice): reference = ref_long.wav, speaker CFG 1.5 (similarity 0.74 vs 0.63 at 1.0;
2.0 starts garbling words).
"""
import argparse
import base64
import io
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import numpy as np
import requests
import soundfile as sf

os.environ.setdefault('HF_HOME', str(Path(__file__).resolve().parent.parent / 'assets' / 'models' / 'hf'))

ROOT = Path(__file__).resolve().parent.parent
SERVER = 'http://127.0.0.1:1919'
SR = 48000
SESSION = {'X-TTS-Session-ID': f'reel-{uuid.uuid4().hex[:8]}'}


def register_voice(ref):
    b64 = base64.b64encode(Path(ref).read_bytes()).decode()
    r = requests.post(f'{SERVER}/v2/speakers', headers=SESSION, timeout=300,
                      json={'label': Path(ref).parent.name, 'speaker_audio_base64': b64, 'speaker_audio_name': Path(ref).name})
    r.raise_for_status()
    return r.json()['id']


def tts(text, voice_id, lang, seed, cfg, temperature):
    body = {'text': text, 'language': lang, 'stream': False, 'format': 'wav', 'seed': seed,
            'speaker_embedding_id': voice_id, 'speaker_mode': 'reference', 'speaker_cfg_scale': cfg}
    if temperature is not None:
        body['temperature'] = temperature
    r = requests.post(f'{SERVER}/v2/generate', headers=SESSION, json=body, timeout=600)
    if r.status_code != 200:
        raise RuntimeError(f'{r.status_code}: {r.text[:300]}')
    audio, sr = sf.read(io.BytesIO(r.content), dtype='float32')
    return audio, sr


def embedding(audio_path):
    b64 = base64.b64encode(Path(audio_path).read_bytes()).decode()
    r = requests.post(f'{SERVER}/v2/speakers', headers=SESSION, timeout=300,
                      json={'label': 'take', 'speaker_audio_base64': b64, 'speaker_audio_name': Path(audio_path).name})
    r.raise_for_status()
    e = requests.get(f"{SERVER}/v2/speakers/{r.json()['id']}/embedding", headers=SESSION, timeout=60).json()
    v = np.array(e['embedding'], dtype=np.float32)
    return v / np.linalg.norm(v)


def clarity(clip48k, lang):
    import mlx_whisper  # lazy: only needed for --best-of / --check
    a16 = clip48k[::3].astype(np.float32)
    res = mlx_whisper.transcribe(a16, path_or_hf_repo='mlx-community/whisper-large-v3-turbo', language=lang,
                                 word_timestamps=True, condition_on_previous_text=False)
    probs = [w.get('probability', 0) for seg in res['segments'] for w in seg.get('words', [])]
    return float(np.mean(probs)) if probs else 0.0


def to48k_trimmed(audio, sr):
    raw = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'f32le', '-ar', str(sr), '-ac', '1',
                          '-i', '-', '-af', 'silenceremove=start_periods=1:start_threshold=-45dB,areverse,'
                          'silenceremove=start_periods=1:start_threshold=-45dB,areverse', '-ar', str(SR),
                          '-f', 'f32le', '-'], input=audio.astype(np.float32).tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def parse_script(text):
    lines = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith('#'):
            continue
        m = re.search(r'\[pause=([\d.]+)\]\s*$', ln)
        pause = float(m.group(1)) if m else None
        lines.append((re.sub(r'\[pause=[\d.]+\]\s*$', '', ln).strip(), pause))
    return lines


def convert_rvc(wav, prof_dir, rvc):
    """In place: the creator's trained RVC model (tools/voice_train.sh) re-voices the ZONOS3 take; timing is kept."""
    applio = ROOT / 'vendor' / 'applio'
    if not (applio / '.venv' / 'bin' / 'python').exists():
        sys.exit('trained voice model needs Applio: run tools/setup_clone.sh (or pass --no-rvc)')
    conv = wav.with_suffix('.rvc.wav')
    subprocess.run([str(applio / '.venv' / 'bin' / 'python'), 'core.py', 'infer', '--input-path', str(wav.resolve()),
                    '--output-path', str(conv.resolve()), '--pth-path', str(prof_dir / rvc['model']),
                    '--index-path', str(prof_dir / rvc['index']), '--pitch', '0',
                    '--index-rate', str(rvc.get('index_rate', 0.75)), '--protect', str(rvc.get('protect', 0.33)),
                    '--f0-method', 'rmvpe', '--embedder-model', 'contentvec'],
                   cwd=applio, check=True, capture_output=True)
    conv.replace(wav)
    print(f"re-voiced with {rvc['model']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('text', nargs='?')
    ap.add_argument('--script')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--voice', default='theboringfounder', help='folder in assets/voice/')
    ap.add_argument('--ref', default=None, help='reference wav (default: profile default_reference)')
    ap.add_argument('--lang', default=None, help='ZONOS3 language code (default: profile language, hi)')
    ap.add_argument('--seed', type=int, default=7)
    ap.add_argument('--cfg', type=float, default=None, help='speaker CFG (1 = off; >1 = closer to the reference voice; default: profile cfg or 1.5)')
    ap.add_argument('--best-of', type=int, default=1, help='takes per line; keeps the best (2-3 recommended for publishing)')
    ap.add_argument('--temperature', type=float, default=None)
    ap.add_argument('--gap', type=float, default=0.22, help='silence between lines (s)')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--no-align', action='store_true', help='skip writing words.json/words.txt')
    ap.add_argument('--no-rvc', action='store_true', help="skip the profile's trained voice model (raw ZONOS3 voice)")
    a = ap.parse_args()

    prof_dir = ROOT / 'assets' / 'voice' / a.voice
    prof = json.loads((prof_dir / 'profile.json').read_text())
    ref = Path(a.ref) if a.ref else prof_dir / prof['default_reference']
    lang = a.lang or prof.get('language', 'hi')
    a.cfg = a.cfg or prof.get('cfg', 1.5)
    lines = parse_script(Path(a.script).read_text()) if a.script else [(a.text, None)]
    if not lines or not lines[0][0]:
        sys.exit('nothing to say')
    try:
        requests.get(f'{SERVER}/v2/health', timeout=5).raise_for_status()
    except Exception:  # noqa: BLE001
        sys.exit('ZONOS3 server not running: start it with tools/voice_server.sh (first time: tools/setup_voice.sh)')

    vid = register_voice(ref)
    ref_emb = embedding(ref) if a.best_of > 1 else None
    parts, segs, t = [], [], 0.0
    tmpdir = Path(a.out).parent
    for i, (text, pause) in enumerate(lines):
        best = None
        for k in range(a.best_of * 3):
            if best is not None and k >= a.best_of:
                break
            audio, sr = tts(text, vid, lang, a.seed + i + 1000 * k, a.cfg, a.temperature)
            clip = to48k_trimmed(audio, sr)
            if len(clip) < 0.3 * SR:  # ZONOS3 sometimes returns an empty take: try another seed
                print(f'    take {k + 1}: empty, retrying', flush=True)
                continue
            if a.best_of == 1:
                best = (0, clip)
                break
            take = tmpdir / f'.take_{i}_{k}.wav'
            sf.write(str(take), clip, SR)
            sim = float(embedding(take) @ ref_emb)
            clr = clarity(clip, lang)
            take.unlink()
            score = 0.6 * sim + 0.4 * clr
            print(f'    take {k + 1}: sim={sim:.3f} clarity={clr:.3f} score={score:.3f}', flush=True)
            if best is None or score > best[0]:
                best = (score, clip)
        clip = best[1]
        segs.append({'i': i, 'text': text, 's': round(t, 3), 'e': round(t + len(clip) / SR, 3)})
        gap = a.gap if pause is None else pause
        parts += [clip, np.zeros(int(gap * SR), dtype=np.float32)]
        t += len(clip) / SR + gap
        print(f'[{i + 1}/{len(lines)}] {len(clip) / SR:5.2f}s  {text[:70]}', flush=True)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix('.raw.wav')
    sf.write(str(tmp), np.concatenate(parts[:-1]), SR)
    if prof.get('rvc') and not a.no_rvc:
        convert_rvc(tmp, prof_dir, prof['rvc'])
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(tmp), '-af',
                    'loudnorm=I=-16:TP=-1.5:LRA=9', '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', str(out)], check=True)
    tmp.unlink()
    out.with_suffix('.segments.json').write_text(json.dumps(segs, ensure_ascii=False, indent=1))
    print(f'wrote {out} ({t - (a.gap if lines[-1][1] is None else lines[-1][1]):.1f}s), {out.with_suffix(".segments.json").name}')
    if not a.no_align:
        sys.path.insert(0, str(ROOT / 'tools'))
        from align_vo import align
        print(f'aligned {len(align(out, lang))} script words -> {out.parent}/words.txt')
    if a.check:
        chk = out.parent / f'{out.stem}_check'
        chk.mkdir(exist_ok=True)
        subprocess.run([sys.executable, str(ROOT / 'tools' / 'transcribe.py'), str(out), '--out', str(chk), '--lang', 'hi'],
                       check=True, capture_output=True)
        print('ASR check:', ' '.join(w['w'] for w in json.loads((chk / 'words.json').read_text())))


if __name__ == '__main__':
    main()
