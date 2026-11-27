#!/usr/bin/env python3
"""Pick the voice-profile reference that clones closest to the creator's real voice (needs tools/voice_server.sh).

  .venv/bin/python tools/voice_tune.py --voice theboringfounder --real a.wav b.wav ... [--script work/x/script.txt]

Generates a few test lines with every ref_*.wav (and ref_long.wav) x speaker-CFG values, scores each take against the
mean embedding of the --real recordings, prints the ranking and writes the winner into profile.json
("default_reference", "cfg") so tools/voiceover.py uses it by default.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf

import voiceover as vo

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--voice', default='theboringfounder')
    ap.add_argument('--real', nargs='+', required=True, help='clean recordings of the real voice')
    ap.add_argument('--script', help='test lines (default: three built-in Hinglish lines)')
    ap.add_argument('--cfg', type=float, nargs='+', default=[1.3, 1.5])
    a = ap.parse_args()

    prof_dir = ROOT / 'assets' / 'voice' / a.voice
    prof = json.loads((prof_dir / 'profile.json').read_text())
    lines = [t for t, _ in vo.parse_script(Path(a.script).read_text())][:3] if a.script else [
        'आज हम बात करेंगे कि AI tools से तुम्हारी job पे क्या असर पड़ेगा।',
        'तीस लाख engineers हर साल निकलते हैं, पर सिर्फ़ कुछ ही top companies में जाते हैं।',
        'इसे save करो, और अगले हफ्ते हम deploy करना सीखेंगे।']
    target = np.mean([vo.embedding(r) for r in a.real], axis=0)
    target /= np.linalg.norm(target)
    tmp = prof_dir / '.tune_take.wav'
    results = []
    for ref in sorted(prof_dir.glob('ref_*.wav')):
        vid = vo.register_voice(ref)
        for cfg in a.cfg:
            sims = []
            for i, text in enumerate(lines):
                clip = vo.to48k_trimmed(*vo.tts(text, vid, prof.get('language', 'hi'), 7 + i, cfg, None))
                if len(clip) < 0.3 * vo.SR:
                    continue
                sf.write(str(tmp), clip, vo.SR)
                sims.append(float(vo.embedding(tmp) @ target))
            score = float(np.mean(sims)) if sims else -1
            results.append((score, ref.name, cfg))
            print(f'{ref.name:14s} cfg={cfg}  sim={score:.3f}', flush=True)
    tmp.unlink(missing_ok=True)
    results.sort(reverse=True)
    best = results[0]
    print(f'best: {best[1]} cfg={best[2]} sim={best[0]:.3f}')
    prof.update({'default_reference': best[1], 'cfg': best[2], 'tuned_sim': round(best[0], 3)})
    (prof_dir / 'profile.json').write_text(json.dumps(prof, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
