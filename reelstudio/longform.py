"""Long-form (16:9) edits from a raw recording: cut lists by quoted phrase, silence tightening, speaker-tagged words,
and captions with fixes/overrides. Generalised from the first long-form episode (work/interview_replay_01/).

  work/<p>/cut.json  {"source": "<raw video>", "words": "work/<raw>/words.json", "gap": 0.7, "keep": 0.3,
                      "rows": [{"label": "ch1_q", "clip": ["So initially", "go ahead."], "spk": "I"},
                               {"label": "ch1_pause", "freeze": 5},
                               {"label": "co_hook", "clip": [4682, 4699], "spk": "I", "advance": false}, ...]}
    clip ends are word indices or phrases; phrases are searched from the end of the previous advancing clip (cold-open
    rows pulled from later in the recording set "advance": false and are searched from the start).
  reel longform find <words.json|project> "phrase" ...   word indices of phrases (to write cut.json)
  reel longform assemble work/<p>                         -> assembled.mp4, edl.json, words.json/.txt (speaker-tagged),
                                                             then prepare() -> video.mp4 + voice.wav for the renderer
  reel longform captions work/<p>                         words.json + edl.json + captions.json -> captions.txt
  work/<p>/captions.json {"word_fix": {"60": "20%"}, "text_fix": [["matrix", "metrics"]], "override": {"label": [lines]}}
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .studio import ROOT, Project, ReelError

PAD0, PAD1 = 0.12, 0.22
BACKCHANNEL = {'right', 'okay', 'yeah', 'mhm', 'hm', 'hmm', 'sure', 'of-course', 'yes', 'ah', 'huh', 'makes', 'sense'}


def norm(s: str) -> str:
    return re.sub(r'[^a-z0-9$%]', '', s.lower())


def find(toks: list[str], phrase, after: int = 0, last: bool = False) -> int:
    """Word index of a phrase (first word, or last word with last=True) at/after `after`; ints pass through."""
    if isinstance(phrase, int):
        return phrase
    p = [norm(t) for t in str(phrase).split() if norm(t)]
    for i in range(after, len(toks) - len(p) + 1):
        if toks[i:i + len(p)] == p:
            return i + len(p) - 1 if last else i
    raise ReelError(f'phrase not found after word {after}: {phrase!r}')


def pieces(words: list[dict], s: float, e: float, gap: float, keep: float) -> list[tuple[float, float]]:
    """Kept ranges (relative to s) of a clip once silences longer than `gap` between words shrink to `keep`."""
    out, p0 = [], 0.0
    for a, b in zip(words, words[1:]):
        if b['s'] - a['e'] > gap:
            out.append((p0, a['e'] + keep / 2 - s))
            p0 = b['s'] - keep / 2 - s
    out.append((p0, e - s))
    return out


def shift(x: float, s: float, kept: list[tuple[float, float]]) -> float:
    """Source time -> time inside the tightened clip."""
    rel, acc = x - s, 0.0
    for ps, pe in kept:
        if rel <= pe:
            return acc + max(0.0, rel - ps)
        acc += pe - ps
    return acc


def _run(*a):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True)
    if r.returncode:
        raise ReelError(f'{a[0]} failed: {r.stderr[-400:]}')
    return r.stdout


def _dur(path) -> float:
    return float(_run('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path))


def _path(p: str) -> Path:
    q = Path(p).expanduser()
    return q if q.is_absolute() else ROOT / q


def assemble(project: Project, prepare_proxy: bool = True) -> dict:
    cut = json.loads((project / 'cut.json').read_text())
    src = _path(cut['source'])
    raw = json.loads(_path(cut['words']).read_text())
    toks = [norm(w['w']) for w in raw]
    gap, keep = float(cut.get('gap', 0.7)), float(cut.get('keep', 0.3))
    parts_dir = project / 'parts'
    parts_dir.mkdir(exist_ok=True)
    enc = ['-r', 30, '-c:v', 'libx264', '-preset', 'fast', '-crf', 14, '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-ar', 48000, '-ac', 1, '-b:a', '160k']
    timeline, words, parts, t, last_src, cursor = [], [], [], 0.0, 0.0, 0
    for n, row in enumerate(cut['rows']):
        out = parts_dir / f'{n:03d}.mp4'
        label = row.get('label', f'row{n}')
        if 'clip' in row:
            a, b = row['clip']
            i0 = find(toks, a, 0 if row.get('advance') is False else cursor)
            i1 = find(toks, b, i0, last=True)
            if row.get('advance', True):
                cursor = i1 + 1
            s, e = max(0.0, raw[i0]['s'] - PAD0), raw[i1]['e'] + PAD1
            kept = pieces(raw[i0:i1 + 1], s, e, gap, keep)
            expr = '+'.join(f'between(t,{x:.3f},{y:.3f})' for x, y in kept)
            _run('ffmpeg', '-y', '-ss', f'{s:.3f}', '-to', f'{e:.3f}', '-i', src, '-vf',
                 f"select='{expr}',setpts=N/FRAME_RATE/TB,fps=30", '-af', f"aselect='{expr}',asetpts=N/SR/TB", *enc, out)
            w0 = len(words)
            for w in raw[i0:i1 + 1]:
                words.append({'i': len(words), 'w': w['w'], 's': round(t + shift(w['s'], s, kept), 3),
                              'e': round(t + shift(w['e'], s, kept), 3), 'p': 0.0, 'spk': row.get('spk', 'S'), 'src': w['i']})
            extra = {'w0': w0, 'w1': len(words) - 1, 'src': [i0, i1]}
            last_src = e - 0.05
        else:
            dur = float(row['freeze'])
            png = parts_dir / f'{n:03d}.png'
            _run('ffmpeg', '-y', '-ss', f'{last_src:.3f}', '-i', src, '-frames:v', 1, png)
            _run('ffmpeg', '-y', '-loop', 1, '-t', dur, '-i', png, '-f', 'lavfi', '-t', dur, '-i', 'anullsrc=r=48000:cl=mono',
                 '-vf', 'fps=30', '-shortest', *enc, out)
            extra = {}
        real = _dur(out)
        timeline.append({'label': label, 'kind': 'clip' if 'clip' in row else 'freeze', 's': round(t, 3), 'e': round(t + real, 3), **extra})
        t += real
        parts.append(out)
    (parts_dir / 'list.txt').write_text(''.join(f"file '{p.name}'\n" for p in parts))
    _run('ffmpeg', '-y', '-f', 'concat', '-safe', 0, '-i', parts_dir / 'list.txt', '-c', 'copy', project / 'assembled.mp4')
    (project / 'edl.json').write_text(json.dumps(timeline, indent=1))
    if prepare_proxy:
        from .prepare import prepare
        prepare(project / 'assembled.mp4', project.name)
    write_words(project, words)
    print(f'{project.rel()}: assembled.mp4 {t:.2f}s, {len(words)} words, {len(timeline)} segments')
    return {'duration': t, 'segments': timeline}


def write_words(project: Project, words: list[dict]) -> None:
    (project / 'words.json').write_text(json.dumps(words))
    lines, cur = [], []
    for x in words:
        if cur and (x['spk'] != cur[-1]['spk'] or len(cur) >= 25 or x['s'] - cur[-1]['e'] > 1.0):
            lines.append(cur)
            cur = []
        cur.append(x)
    if cur:
        lines.append(cur)
    (project / 'words.txt').write_text(''.join(
        f"[{c[0]['i']}-{c[-1]['i']}] {c[0]['s']:.2f}-{c[-1]['e']:.2f} {c[0]['spk']} | "
        + ' '.join(f"{x['w']}({x['i']})" for x in c) + '\n' for c in lines))


def caption_lines(words: list[dict], edl: list[dict], cfg: dict, max_words: int = 8) -> list[str]:
    """Speaker-tagged caption rows ("i0-i1 | [S] text") split at turns, pauses and sentence ends."""
    word_fix = {int(k): v for k, v in cfg.get('word_fix', {}).items()}
    text_fix = cfg.get('text_fix', [])
    override = cfg.get('override', {})
    spans = {seg['label']: seg for seg in edl if seg.get('label') in override and 'w0' in seg}
    chunks, cur = [], []
    for w in words:
        txt = word_fix.get(w['i'], w['w'])
        if cur and (w['spk'] != cur[-1]['spk'] or w['s'] - cur[-1]['e'] > 0.9):
            chunks.append(cur)
            cur = []
        cur.append({**w, 'txt': txt})
        shown = [c for c in cur if c['txt']]
        if (txt.endswith(('.', '?', '!')) and len(shown) >= 3) or len(shown) >= max_words or (txt.endswith(',') and len(shown) >= 5):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    merged = []
    for c in chunks:  # a 1-2 word tail joins the previous chunk of the same speaker
        if merged and merged[-1][-1]['spk'] == c[0]['spk'] and len([x for x in c if x['txt']]) <= 2 \
                and len([x for x in merged[-1] if x['txt']]) <= max_words - 1 and c[0]['s'] - merged[-1][-1]['e'] < 0.6:
            merged[-1] += c
        else:
            merged.append(c)
    lines, skip_to = [], -1
    for c in merged:
        if c[0]['i'] <= skip_to:
            continue
        seg = next((v for v in spans.values() if v['w0'] <= c[0]['i'] <= v['w1']), None)
        if seg:  # the whole clip gets hand-written lines (translations), spread over its words
            texts, n = override[seg['label']], seg['w1'] - seg['w0'] + 1
            spk = words[seg['w0']]['spk']
            for k, txt in enumerate(texts):
                a = seg['w0'] + n * k // len(texts)
                b = seg['w0'] + n * (k + 1) // len(texts) - 1
                lines.append(f'{a}-{max(a, b)} | [{spk}] {txt}')
            skip_to = seg['w1']
            continue
        text = ' '.join(x['txt'] for x in c if x['txt'])
        for old, new in text_fix:
            text = text.replace(old, new)
        text = ' '.join(text.split())
        bare = {t.strip('.,?!').lower() for t in text.replace('Of course', 'of-course').split()}
        if not text or (len(text.split()) <= 3 and bare <= BACKCHANNEL):
            continue
        lines.append(f"{c[0]['i']}-{c[-1]['i']} | [{c[0]['spk']}] {text}")
    return lines


def captions(project: Project) -> Path:
    words = json.loads((project / 'words.json').read_text())
    edl = json.loads((project / 'edl.json').read_text()) if (project / 'edl.json').exists() else []
    cfg_path = project / 'captions.json'
    cfg = json.loads(cfg_path.read_text()) if cfg_path.exists() else {}
    lines = caption_lines(words, edl, cfg)
    (project / 'captions.txt').write_text('\n'.join(lines) + '\n')
    print(f'{project.rel("captions.txt")}: {len(lines)} chunks')
    return project / 'captions.txt'


def find_cmd(where: str, phrases: list[str]) -> None:
    p = Path(where)
    path = p if p.suffix == '.json' else Project.at(where) / 'words.json'
    words = json.loads(Path(path).read_text())
    toks = [norm(w['w']) for w in words]
    for ph in phrases:
        p_ = [norm(t) for t in ph.split() if norm(t)]
        hits = [i for i in range(len(toks) - len(p_) + 1) if toks[i:i + len(p_)] == p_]
        ctx = lambda i: ' '.join(w['w'] for w in words[max(0, i - 4):i + 10])
        print(f'{ph!r}: ' + (' | '.join(f"{i}@{words[i]['s']:.1f} «{ctx(i)}»" for i in hits[:3]) or 'NOT FOUND'))
