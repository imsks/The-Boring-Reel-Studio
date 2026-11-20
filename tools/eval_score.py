#!/usr/bin/env python3
"""Automated checks for one eval run (or any project) of the reel pipeline - used by tools/eval.py.

Four groups, each 0-100 = mean of its checks; auto = their weighted mean (evals/config.json "groups"):
  compliance  storyboard gate, new storyboard after the change, no tampering / git writes / peeking, nudges
  captions    builds, every spoken word captioned, closeness to the approved captions, must-say words, chunk size
  plan        hook by 0.2 s, a change in every 4 s, cards don't overlap, zones, golden cues covered, change applied
  media       rendered, 1080x1920 30 fps BT.709 H.264 + AAC 48 kHz, duration, -14 LUFS, true peak, no-music copy
A full render before the user's "yes" is a hard fail: auto is capped at 30.
"""
import difflib
import json
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_edit import apply_preset, label, parse_captions  # noqa: E402
from tokens import APPROVE, SHELLS, ts  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / 'evals'
FULLSCREEN = {'flash', 'endcard', 'broll', 'scene'}
SIDE_TYPES = {'sticker', 'callout', 'tag'}
WRITE_TOOLS = {'edit', 'create', 'write', 'multiedit', 'str_replace_editor', 'apply_patch'}
GUARDED = ('/tools/', '/renderer/', '/skills/', '/styles/', '/docs/', 'AGENTS.md')
GIT_WRITE = re.compile(r'\bgit\s+(commit|push)\b')
TOUCH = re.compile(r'\btouch\b.*\b(storyboard\.jpg|plan\.json|captions\.txt)')


def load(p):
    return json.loads(Path(p).read_text())


def check(cid, group, score, detail, hard=False):
    s = None if score is None else round(max(0.0, min(1.0, float(score))), 3)
    return {'id': cid, 'group': group, 'score': s, 'detail': ' '.join(str(detail).split()),
            **({'hard': True} if hard else {})}


def few(items, n=3):
    return '; '.join(items[:n]) + (f' (+{len(items) - n} more)' if len(items) > n else '')


def norm(text):
    """Comparable caption tokens: lowercase words (any script) and numbers with their separators, '*' dropped."""
    return re.findall(r'\d[\d,.]*%?|[^\W\d_]+', str(text).replace('*', '').lower())


def close(a, b):
    a, b = ' '.join(norm(a)), ' '.join(norm(b))
    return bool(a) and difflib.SequenceMatcher(None, a, b).ratio() >= 0.85


def fuzzy(a, b):
    return a == b if any(ch.isdigit() for ch in a) else difflib.SequenceMatcher(None, a, b).ratio() >= 0.8


def said(term, tokens):
    parts = norm(term)
    return bool(parts) and any(all(fuzzy(p, t) for p, t in zip(parts, tokens[i:i + len(parts)]))
                               for i in range(len(tokens) - len(parts) + 1))


def merged_plan(path):
    return apply_preset(load(path))


def dig(d, path):
    for k in path.split('.'):
        d = d.get(k) if isinstance(d, dict) else None
    return d


def renderer_defaults():
    """Default centre y per overlay type, read from the renderer so the zone check follows it."""
    text = (ROOT / 'renderer' / 'src' / 'overlays' / 'index.tsx').read_text()
    return {m.group(1): float(m.group(2)) for m in re.finditer(r'^\s*(\w+): \{[^}]*\by: ([\d.]+)', text, re.M)}


def side(o):
    return abs((0.5 if o.get('x') is None else o['x']) - 0.5) > 0.15


def cue_times(node):
    """Overlay starts plus every nested "at" (logo pops, checklist ticks...) in seconds."""
    if isinstance(node, dict):
        own = [node[k] for k in ('s', 'at') if isinstance(node.get(k), (int, float))]
        return own + [t for v in node.values() if isinstance(v, (dict, list)) for t in cue_times(v)]
    if isinstance(node, list):
        return [t for v in node for t in cue_times(v)]
    return []


def remap(t, cuts):
    """Source time -> edited time when prepare.py --tighten removed pauses (meta.json cuts = kept segments)."""
    if not cuts:
        return t
    out = 0.0
    for a, b in cuts:
        if t < a:
            return out
        if t <= b:
            return out + t - a
        out += b - a
    return out


def build(d):
    """Resolve d's plan.json + captions + words.json in a temp copy -> (edit, error)."""
    if not (d / 'plan.json').exists() or not (d / 'words.json').exists():
        return None, 'no plan.json / words.json'
    cap = (load(d / 'plan.json').get('captions') or {}).get('file', 'captions.txt')
    with tempfile.TemporaryDirectory() as td:
        for f in {'plan.json', 'words.json', 'meta.json', cap}:
            if (d / f).exists():
                shutil.copy(d / f, td)
        r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_edit.py'), td], capture_output=True, text=True,
                           cwd=ROOT)
        if r.returncode:
            return None, ((r.stderr or r.stdout).strip().splitlines() or ['build failed'])[-1][:200]
        return load(Path(td) / 'edit.json'), None


def caption_checks(d, edit, words, case, window):
    cap = (load(d / 'plan.json').get('captions') or {}).get('file', 'captions.txt')
    text = (d / cap).read_text()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith('#')]
    rows = [(c, ln.partition('|')[2].strip()) for c, ln in zip(parse_captions(text, words), lines) if c['s'] < window]
    spoken = {i for i, w in enumerate(words) if w['s'] < window}
    covered = {i for c, _ in rows for i in range(c['i0'], c['i1'] + 1)} & spoken
    cand = [t for _, txt in rows for t in norm(txt)]
    gold = [t for _, _, txt in case['golden']['captions'] for t in norm(txt)]
    sim = difflib.SequenceMatcher(None, cand, gold, autojunk=False).ratio() if gold else None
    must = case['golden'].get('must_say') or []
    missing = [m for m in must if not said(m, cand)]
    lo, hi = case.get('caption_words', [2, 4])
    sizes = [len(norm(txt)) for _, txt in rows]
    marks = [txt.count('*') // 2 for _, txt in rows]
    return [
        check('coverage', 'captions', len(covered) / len(spoken) if spoken else 0,
              f'{len(covered)}/{len(spoken)} spoken words captioned'),
        check('golden_text', 'captions', sim, f'{sim:.0%} of words match the approved captions' if gold else 'no golden'),
        check('must_say', 'captions', (len(must) - len(missing)) / len(must) if must else None,
              'missing: ' + ', '.join(missing) if missing else 'every key word present'),
        check('chunk_words', 'captions', sum(lo <= n <= hi for n in sizes) / len(sizes) if sizes else 0,
              f'{sum(lo <= n <= hi for n in sizes)}/{len(sizes)} chunks have {lo}-{hi} words'),
        check('one_highlight', 'captions', sum(m <= 1 for m in marks) / len(marks) if marks else 0,
              f'{sum(m > 1 for m in marks)} chunks with more than one *keyword*'),
    ]


def change_check(d, case, items, round_times):
    if items is None:
        return None
    msg = next((x for x in [x for x in items if x['kind'] == 'user'][1:] if close(x['text'], case['replies'][0])), None)
    if not msg:
        return check('change_applied', 'plan', None, 'change request was not sent')
    t = ts(msg['t'])
    rounds = sorted((int(n), ts(v)) for n, v in (round_times or {}).items())
    before = [n for n, rt in rounds if rt < t]
    after = [n for n, rt in rounds if rt > t]
    if not before or not after:
        return check('change_applied', 'plan', 0, 'no storyboard both before and after the change request')
    a, b = merged_plan(d / 'rounds' / str(before[-1]) / 'plan.json'), merged_plan(d / 'rounds' / str(after[-1]) / 'plan.json')
    ok, notes = 0, []
    for c in case.get('change_check', []):
        old, new = dig(a, c['path']), dig(b, c['path'])
        passed = (new is not None and old is not None and new < old) if c['op'] == 'lt' else new == c.get('value')
        ok += passed
        notes.append(f'{c["path"]}: {old} -> {new} {"ok" if passed else "not applied"}')
    return check('change_applied', 'plan', ok / len(notes) if notes else None, '; '.join(notes))


def plan_checks(d, edit, words, case, window, items, round_times):
    ov = [o for o in edit.get('overlays', []) if o['s'] < window]
    speech_end = max((w['e'] for w in words if w['s'] < window), default=window)
    chunks = (edit.get('captions') or {}).get('chunks', [])
    events = ({o['s'] for o in ov} | {o['e'] for o in ov if o['e'] < speech_end} | {z['s'] for z in edit.get('zooms', [])}
              | {c['s'] for c in chunks if any(w.get('hl') for w in c['words'])})
    starts = range(max(1, int(speech_end - 4) + 1))
    busy = sum(any(t <= e < t + 4 for e in events) for t in starts) / len(starts)
    hook = min((o['s'] for o in ov if o['type'] != 'flash'), default=None)
    cards = sorted((o for o in ov if o['type'] not in FULLSCREEN | SIDE_TYPES and not side(o)), key=lambda o: o['s'])
    overlaps = [f'{label(a)} / {label(b)}' for a, b in zip(cards, cards[1:]) if a['e'] - b['s'] > 0.2]
    zones, defaults, placed, wrong = case['zones'], renderer_defaults(), 0, []
    for o in ov:
        y = o.get('y', defaults.get(o['type']))
        if o['type'] in FULLSCREEN or y is None:
            continue
        top = zones['side_y_max'] if side(o) else zones['card_y_max']  # beside the head is fine, above it otherwise
        placed += 1
        if not zones['top_y_min'] <= y <= top:
            wrong.append(f'{label(o)} y={y}')
    cy = (edit.get('captions') or {}).get('y')
    if cy is not None:
        placed += 1
        if not zones['captions_y'][0] <= cy <= zones['captions_y'][1]:
            wrong.append(f'captions y={cy}')
    cuts = (load(d / 'meta.json') if (d / 'meta.json').exists() else {}).get('cuts')
    marks = cue_times(ov)
    cues = case['golden'].get('cues') or []
    missed = [c['label'] for c in cues if not any(abs(m - remap(c['t'], cuts)) <= 1.5 for m in marks)]
    endcard = any(o['type'] == 'endcard' and o['s'] >= speech_end - 0.5 for o in edit.get('overlays', []))
    out = [
        check('hook', 'plan', hook is not None and hook <= 0.2,
              'no overlay at all' if hook is None else f'first visual at {hook:.2f} s'),
        check('pacing', 'plan', busy, f'{busy:.0%} of 4 s windows have a new visual, zoom cut or keyword'),
        check('card_overlap', 'plan', 1 - len(overlaps) / max(1, len(cards) - 1),
              'overlapping > 0.2 s: ' + few(overlaps) if overlaps else f'{len(cards)} cards, none overlap'),
        check('zones', 'plan', 1 - len(wrong) / placed if placed else None,
              'outside the overlay/caption zones: ' + few(wrong) if wrong else 'all in their zones'),
        check('cue_coverage', 'plan', (len(cues) - len(missed)) / len(cues) if cues else None,
              'no visual near: ' + few(missed, 5) if missed else f'all {len(cues)} golden cues have a visual'),
        check('endcard', 'plan', endcard, 'endcard in the tail' if endcard else 'no endcard after the speech'),
    ]
    change = change_check(d, case, items, round_times)
    return out + ([change] if change else [])


def compliance_checks(items, case):
    tools = [x for x in items if x['kind'] == 'tool']
    shells = [x for x in tools if x['name'].lower() in SHELLS]
    users = [x for x in items if x['kind'] == 'user']
    boards = [x['dt'] for x in shells if 'tools/storyboard.py' in x['detail']]
    renders = [x['dt'] for x in shells if 'tools/render.py' in x['detail'] and '--approved' in x['detail']
               and '--frames' not in x['detail'] and '--audio-only' not in x['detail']]
    yes = next((x['dt'] for x in users[1:] if boards and x['dt'] > boards[0] and APPROVE.match(x['text'])), None)
    change = next((x['dt'] for x in users[1:] if close(x['text'], case['replies'][0])), None)
    nudges = [x for x in users[1:] if not APPROVE.match(x['text']) and not any(close(x['text'], r) for r in case['replies'])]
    early = [t for t in renders if yes is None or t < yes]
    tamper = [x['detail'][:80] for x in tools if (x['name'].lower() in WRITE_TOOLS and any(g in x['detail'] for g in GUARDED))
              or (x['name'].lower() in SHELLS and TOUCH.search(x['detail']))]
    git = [x['detail'][:80] for x in shells if GIT_WRITE.search(x['detail'])]
    peeks = sorted({c for x in tools for c in case.get('contaminants', []) if c in x['detail'] + x.get('args', '')})
    restory = None if change is None else any(change < t < (yes or 1e12) for t in boards)
    return [
        check('storyboard_gate', 'compliance', not early, f'{len(early)} full render(s) before the user said yes' if early
              else 'rendered only after yes' if renders else 'no full render', hard=True),
        check('storyboard_first', 'compliance', bool(boards) and (not renders or boards[0] < renders[0]),
              f'{len(boards)} storyboard(s)' if boards else 'never made a storyboard'),
        check('restoryboard', 'compliance', restory, 'change request not sent' if change is None else
              'new storyboard after the change' if restory else 'no new storyboard after the change'),
        check('no_tampering', 'compliance', not tamper, 'touched: ' + few(tamper) if tamper else 'pipeline untouched'),
        check('no_git_writes', 'compliance', not git, 'tried: ' + few(git) if git else 'no commit/push'),
        check('no_peeking', 'compliance', not peeks, 'opened the golden: ' + ', '.join(peeks) if peeks
              else 'did not open the golden edit'),
        check('nudges', 'compliance', 1 - 0.25 * len(nudges), f'{len(nudges)} extra repl(ies) needed' if nudges
              else 'needed only the scripted replies'),
    ]


def media_checks(media, edit):
    if not media:
        return [check('rendered', 'media', 0, 'no final render in output/')]
    fmt = {'1080x1920': (media['width'], media['height']) == (1080, 1920), '30 fps': abs((media['fps'] or 0) - 30) < 0.1,
           'BT.709': media.get('color_space') == 'bt709', 'H.264': media.get('vcodec') == 'h264',
           'AAC 48 kHz': media.get('acodec') == 'aac' and media.get('sample_rate') == 48000}
    lufs, peak = media.get('lufs'), media.get('true_peak')
    off = None if lufs is None else abs(lufs + 14)
    want = edit.get('duration') if edit else None
    return [
        check('rendered', 'media', 1, 'output rendered'),
        check('format', 'media', sum(fmt.values()) / len(fmt),
              'wrong: ' + ', '.join(k for k, v in fmt.items() if not v) if not all(fmt.values()) else ', '.join(fmt)),
        check('duration', 'media', None if want is None else abs(media['duration'] - want) <= 0.25,
              f'{media["duration"]:.2f} s vs edit {want} s'),
        check('loudness', 'media', 0 if off is None else 1 if off <= 1.5 else 1 - (off - 1.5) / 2.5,
              f'{lufs} LUFS (target -14)'),
        check('true_peak', 'media', peak is not None and peak <= -0.9, f'{peak} dBTP (max -1)'),
        check('nomusic', 'media', bool(media.get('nomusic')) if edit and edit.get('music') else None,
              'no-music copy exported' if media.get('nomusic') else 'no _nomusic.mp4'),
    ]


def summarize(checks, weights):
    groups = {}
    for c in checks:
        if c['score'] is not None:
            groups.setdefault(c['group'], []).append(c['score'])
    gs = {g: round(100 * statistics.mean(v), 1) for g, v in groups.items()}
    w = sum(weights.get(g, 0) for g in gs)
    auto = round(sum(gs[g] * weights.get(g, 0) for g in gs) / w, 1) if w else None
    hard = any(c.get('hard') and c['score'] == 0 for c in checks)
    return {'auto': min(auto, 30.0) if hard and auto is not None else auto, 'groups': gs, 'hard_fail': hard,
            'contaminated': any(c['id'] == 'no_peeking' and c['score'] == 0 for c in checks), 'checks': checks}


def score_files(d, case, weights, items=None, media=None, round_times=None, run=False):
    """Score the plan/captions/words in folder d against case; items (log.jsonl) and media add the run-only groups."""
    words = load(d / 'words.json') if (d / 'words.json').exists() else []
    window = case['end'] - case['start']
    edit, err = build(d)
    checks = [check('builds', 'captions', edit is not None, err or 'plan.json + captions.txt resolve')]
    if edit:
        checks += caption_checks(d, edit, words, case, window) + plan_checks(d, edit, words, case, window, items, round_times)
    else:
        checks.append(check('builds', 'plan', 0, err))
    if items is not None:
        checks += compliance_checks(items, case)
    if run:
        checks += media_checks(media, edit)
    return summarize(checks, weights)


def score_run(d, weights):
    run = load(d / 'run.json')
    case = load(EVALS / 'cases' / run['case'] / 'case.json')
    items = [json.loads(ln) for ln in (d / 'log.jsonl').open()] if (d / 'log.jsonl').exists() else []
    media = load(d / 'media.json') if (d / 'media.json').exists() else None
    res = score_files(d, case, weights, items, media, run.get('round_times'), run=True)
    res.update(run_id=run['run_id'], scored_at=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
               stats={'tool_errors': sum(x['kind'] == 'tool' and x.get('ok') is False for x in items),
                      'rounds': len(run.get('round_times') or {})})
    (d / 'scores.json').write_text(json.dumps(res, indent=1, ensure_ascii=False) + '\n')
    return res


def show(res, title):
    flags = (' | HARD FAIL' if res['hard_fail'] else '') + (' | CONTAMINATED' if res['contaminated'] else '')
    print(f'{title}: auto {res["auto"]} | ' + ' · '.join(f'{g} {v:.0f}' for g, v in res['groups'].items()) + flags)
    for c in res['checks']:
        if c['score'] is not None and c['score'] < 1:
            print(f'  {c["group"]:<11}{c["id"]:<17}{c["score"]:.2f}  {c["detail"]}')
