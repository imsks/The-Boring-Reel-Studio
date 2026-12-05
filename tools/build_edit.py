#!/usr/bin/env python3
"""Resolve an agent-authored plan into the renderer's edit.json.

  python3 tools/build_edit.py work/<proj>            # reads plan.json + captions.txt + words.json + meta.json

plan.json   overlays/sfx/zooms/scrim; any "s", "e", "at", "t" value may be a word reference:
            "@12" = start of word 12, "@12e" = end of word 12, "@12+0.3" / "@12e-0.1" = with offset (seconds).
captions.txt  one caption chunk per line:  "i0-i1 | text with *highlight* words"  (indices from words.txt).
            "i0 | text" for a single word. Lines starting with # are comments.
Writes edit.json (all seconds) and prints a summary. Defaults: every overlay gets a sound effect from SFX_DEFAULTS
unless it sets "sfx": null (or a different name) or the plan sets "sfxDefaults": false; "zooms": "auto" makes punch-in
cuts at sentence boundaries; "preset": "<name>" fills unset keys from styles/<name>.json ("edit it like samples/<name>").
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF = re.compile(r'^@(\d+)(e?)([+-][\d.]+)?$')

# type -> (sfx name, gain); played at overlay start
SFX_DEFAULTS = {
    'hook': ('whoosh', 0.45), 'title': ('pop_whoosh', 0.5), 'chip': ('swoosh_soft', 0.45), 'stat': ('impact', 0.4),
    'news': ('paper_slide', 0.7), 'image': ('pop_whoosh', 0.45), 'sticker': ('pop', 0.4), 'logos': ('swoosh_soft', 0.35),
    'checklist': ('swoosh_soft', 0.35), 'terminal': ('swoosh_tech', 0.35), 'post': ('notify', 0.4), 'choice': ('whoosh', 0.35),
    'fork': ('whoosh', 0.35), 'resume': ('paper_page', 0.55), 'week': ('swoosh_soft', 0.35), 'callout': ('scribble', 0.5),
    'flash': ('impact', 0.35), 'endcard': ('whoosh_cinematic', 0.5), 'broll': ('whoosh', 0.4),
    'framework': ('swoosh_tech', 0.4), 'pills': (None, 0), 'scene': ('swoosh_quick', 0.3), 'tag': ('click_ui', 0.3),
    'flow': (None, 0), 'comment': ('pop_whoosh', 0.4),
    # cinematic look (renderer/src/overlays/cinema.tsx)
    'ctitle': ('swoosh_soft', 0.3), 'cnum': ('impact_deep', 0.45), 'spell': (None, 0), 'globe': ('sweep_scifi', 0.3),
    'tokens': (None, 0), 'chat': (None, 0), 'window': ('swoosh_tech', 0.35), 'bars': ('swoosh_tech', 0.3),
    'turns': (None, 0), 'pages': ('paper_page', 0.5), 'chunks': ('paper_slide', 0.45), 'tree': ('swoosh_tech', 0.3),
    'curve': ('swoosh_tech', 0.3), 'cend': ('whoosh_cinematic', 0.5),
}


def load(p):
    return json.loads(Path(p).read_text())


def label(o):
    """Short human label of an overlay, e.g. 'stat 30 LAKH'."""
    text = next((str(o[k]) for k in ('label', 'text', 'headline', 'title', 'value', 'question', 'name', 'kicker')
                 if o.get(k)), '')
    if not text and o.get('lines'):
        text = ' / '.join(map(str, o['lines']))
    return f'{o["type"]} {text}'.strip().replace('\n', ' ').replace('*', '')[:70]


def apply_preset(plan):
    """"preset": "<name>" -> styles/<name>.json "plan" defaults under the plan (plan wins; dicts merge one level)."""
    name = plan.get('preset')
    if not name:
        return plan
    path = ROOT / 'styles' / f'{name}.json'
    if not path.exists():
        raise SystemExit(f"unknown preset {name!r} - see styles/*.json")
    base = load(path).get('plan', {})
    merged = {**base, **plan}
    for k, v in base.items():
        if isinstance(v, dict) and isinstance(plan.get(k), dict):
            merged[k] = {**v, **plan[k]}
    return merged


def resolver(words):
    def res(v):
        if isinstance(v, str):
            m = REF.match(v.strip())
            if not m:
                raise ValueError(f'bad time reference {v!r}')
            w = words[int(m.group(1))]
            return round((w['e'] if m.group(2) else w['s']) + float(m.group(3) or 0), 3)
        return v
    return res


def resolve_tree(node, res):
    if isinstance(node, dict):  # time keys: s, e, at, t and any camelCase "...At" (hlAt, citeAt, ...)
        return {k: (res(v) if (k in ('s', 'e', 'at', 't') or k.endswith('At')) and isinstance(v, (str, int, float))
                    else resolve_tree(v, res))
                for k, v in node.items()}
    if isinstance(node, list):
        return [resolve_tree(x, res) for x in node]
    return node


def parse_captions(text, words):
    rows = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith('#'):
            continue
        rng, _, cap = ln.partition('|')
        a, _, b = rng.strip().partition('-')
        i0, i1 = int(a), int(b or a)
        rows.append((i0, i1, cap.strip()))
    chunks = []
    for n, (i0, i1, cap) in enumerate(rows):
        toks, hl, buf = [], False, cap
        for raw in buf.split():
            start = raw.startswith('*')
            end = raw.endswith('*') and len(raw) > 1
            if start:
                hl = True
            toks.append((raw.strip('*'), hl))
            if end:
                hl = False
        span = words[i0:i1 + 1]
        s0, e0 = span[0]['s'], span[-1]['e']
        if len(span) == len(toks):
            times = [(w['s'], w['e']) for w in span]
        else:  # distribute over the span by character weight
            weights = [max(2, len(t)) for t, _ in toks]
            tot, acc, times = sum(weights), s0, []
            for wt in weights:
                d = (e0 - s0) * wt / tot
                times.append((acc, acc + d))
                acc += d
        chunks.append({'i0': i0, 'i1': i1, 's': s0, 'e': e0,
                       'words': [{'w': t, 's': round(a, 3), 'e': round(b, 3), **({'hl': True} if h else {})}
                                 for (t, h), (a, b) in zip(toks, times)]})
    for n, c in enumerate(chunks):  # continuous captions through short gaps, hide in long pauses
        nxt = chunks[n + 1]['s'] if n + 1 < len(chunks) else None
        c['s'] = round(max(0.0, c['s'] - 0.04), 3)
        c['e'] = round(nxt - 0.04 if nxt is not None and nxt - c['e'] < 0.7 else c['e'] + 0.3, 3)
        c['words'][0]['s'] = max(c['words'][0]['s'], c['s'])
    return chunks


def auto_zooms(chunks, words, duration, scale=1.1, min_len=2.2):
    cuts = [0.0]
    for c in chunks[:-1]:
        last = words[c['i1']]
        nxt_s = words[c['i1'] + 1]['s'] if c['i1'] + 1 < len(words) else last['e']
        sentence_end = last['w'][-1:] in '.?!।,' or nxt_s - last['e'] >= 0.25
        cut = round((last['e'] + nxt_s) / 2, 3)
        if sentence_end and cut - cuts[-1] >= min_len:
            cuts.append(cut)
    cuts.append(duration)
    return [{'s': a, 'e': b, 'scale': scale if i % 2 == 0 else 1.0, 'mode': 'cut'}
            for i, (a, b) in enumerate(zip(cuts, cuts[1:])) if i % 2 == 0]


def default_sfx(o):
    out = []
    name, gain = SFX_DEFAULTS.get(o['type'], (None, 0))
    if 'sfx' in o:
        name = o['sfx']
        gain = o.get('sfxGain', gain or 0.45)
    if name:
        out.append({'t': o['s'], 'name': name, 'gain': gain})
    typ = o['type']
    if typ == 'logos':
        out += [{'t': it['at'], 'name': 'pop', 'gain': 0.45} for it in o.get('items', []) if 'at' in it]
    if typ == 'checklist':
        out += [{'t': it['at'] + 0.15, 'name': 'error' if it.get('state') == 'cross' else 'click_check',
                 'gain': 0.4 if it.get('state') == 'cross' else 0.5} for it in o.get('items', []) if 'at' in it]
    if typ == 'terminal':
        for ln in o.get('lines', []):
            if 'at' in ln and ln.get('kind', 'cmd') == 'cmd':
                out.append({'t': ln['at'], 'name': 'typing', 'gain': 0.3, 'dur': round(len(ln['text']) / o.get('cps', 30), 2)})
            elif 'at' in ln and ln.get('kind') == 'ok':
                out.append({'t': ln['at'], 'name': 'ding', 'gain': 0.4})
    if typ == 'choice' and 'at' in o:
        out += [{'t': o['at'], 'name': 'error_click', 'gain': 0.4}, {'t': o['at'] + 0.12, 'name': 'ding', 'gain': 0.35}]
    if typ == 'fork':
        for k in ('yes', 'no'):
            if 'at' in o.get(k, {}):
                out.append({'t': o[k]['at'], 'name': 'pop' if k == 'yes' else 'pop_dry', 'gain': 0.45})
    if typ == 'resume':
        out += [{'t': it['at'] + 0.25, 'name': 'scribble', 'gain': 0.3} for it in o.get('items', []) if it.get('mark') and 'at' in it]
        if 'stamp' in o and 'at' in o['stamp']:
            out.append({'t': o['stamp']['at'], 'name': 'impact', 'gain': 0.5})
    if typ == 'pills':
        out += [{'t': it['at'], 'name': 'pop', 'gain': 0.4} for it in o.get('items', []) if 'at' in it]
    if typ == 'flow':
        out += [{'t': it['at'], 'name': 'pop', 'gain': 0.4} for it in o.get('items', []) if 'at' in it]
    if typ == 'comment':
        at = o.get('at', o['s'] + 0.3)
        out.append({'t': at, 'name': 'typing', 'gain': 0.3, 'dur': round(len(o.get('text', 'LINK')) / o.get('cps', 8), 2)})
        if 'at' in o.get('reply', {}):
            out.append({'t': o['reply']['at'], 'name': 'pop_message', 'gain': 0.45})
    if typ == 'stat' and o.get('countUp', True):
        out.append({'t': o['s'] + 0.1, 'name': 'riser', 'gain': 0.18})
    if typ == 'cnum' and not o.get('scramble') and o.get('countUp', True):
        out.append({'t': o['s'] + 0.1, 'name': 'riser', 'gain': 0.16})
    if typ == 'cnum' and o.get('scramble'):
        out.append({'t': o['s'] + 0.1, 'name': 'glitch_quick', 'gain': 0.3})
    if typ == 'spell':
        out += [{'t': m['at'], 'name': 'click_ui', 'gain': 0.45} for m in o.get('marks', []) if 'at' in m]
    if typ == 'tokens':
        for i, it in enumerate(o.get('items', [])):
            out.append({'t': it.get('at', o['s'] + 0.15 + i * o.get('stagger', 0.1)), 'name': 'click', 'gain': 0.28})
        if 'hlAt' in o:
            out.append({'t': o['hlAt'], 'name': 'ding', 'gain': 0.35})
    if typ == 'chat':
        for m in o.get('msgs', []):
            if m.get('from') == 'ai':
                out.append({'t': m['at'] + o.get('think', 0.45), 'name': 'pop_message', 'gain': 0.4})
            else:
                text = m['text'].replace('*', '')
                out.append({'t': m['at'], 'name': 'typing', 'gain': 0.3, 'dur': round(len(text) / m.get('cps', 26), 2)})
            if 'badAt' in m:
                out.append({'t': m['badAt'], 'name': 'error', 'gain': 0.45})
            if 'cite' in m and 'citeAt' in m:
                out.append({'t': m['citeAt'], 'name': 'click_check', 'gain': 0.4})
    if typ == 'window':
        out += [{'t': sg['at'], 'name': 'click_ui', 'gain': 0.3} for sg in o.get('segs', []) if 'at' in sg]
        if 'at' in o.get('scroll', {}):
            out.append({'t': o['scroll']['at'], 'name': 'glitch', 'gain': 0.3})
    if typ == 'bars':
        out += [{'t': it['at'], 'name': 'swoosh_short', 'gain': 0.3} for it in o.get('items', []) if 'at' in it]
        lim = o.get('limit')
        if lim:
            for it in o.get('items', []):
                if 'at' in it and it['value'] > lim['value']:
                    out.append({'t': round(it['at'] + 0.55 * o.get('fillDur', 1.1), 3), 'name': 'error', 'gain': 0.4})
    if typ == 'turns':
        out += [{'t': it['at'], 'name': 'coins', 'gain': 0.28} for it in o.get('items', []) if 'at' in it]
    if typ == 'chunks' and 'at' in o.get('hl', {}):
        out.append({'t': o['hl']['at'], 'name': 'ding', 'gain': 0.35})
    if typ == 'tree':
        out += [{'t': lv['at'], 'name': 'pop', 'gain': 0.35} for lv in o.get('levels', []) if 'at' in lv]
    if typ == 'globe' and 'at' in o.get('query', {}):
        out.append({'t': o['query']['at'], 'name': 'sparkle_whoosh', 'gain': 0.35})
    if typ == 'endcard':
        out.append({'t': o['s'] + 0.25 + 0.12 * len(o.get('items', [])), 'name': 'impact_intro', 'gain': 0.4})
    return out


def main():
    proj = Path(sys.argv[1])
    plan = apply_preset(load(proj / 'plan.json'))
    words = load(proj / 'words.json')
    meta = load(proj / 'meta.json') if (proj / 'meta.json').exists() else {}
    res = resolver(words)
    fps = plan.get('fps', meta.get('fps', 30))
    src_dur = meta.get('duration') or plan.get('sourceDuration')
    base = src_dur
    if not base and plan.get('voice'):  # faceless: timeline = voiceover length
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0',
                              str(ROOT / plan['voice'])], capture_output=True, text=True, check=True).stdout
        base = float(out.strip())
    duration = round(plan.get('duration') or (base or 0) + plan.get('tail', 0), 3)

    edit = {k: plan[k] for k in ('meta', 'theme', 'source', 'background', 'voice', 'progressBar', 'music') if k in plan}
    if plan.get('source'):  # framed camera keys may be cued to words ("t": "@12")
        edit['source'] = resolve_tree(plan['source'], res)
    if plan.get('face'):
        edit['face'] = resolve_tree(plan['face'], res)
    edit.update({'fps': fps, 'width': plan.get('width', 1080), 'height': plan.get('height', 1920), 'duration': duration})
    if src_dur:
        edit['sourceDuration'] = src_dur

    cap = plan.get('captions')
    chunks = []
    if cap:
        chunks = parse_captions((proj / cap.get('file', 'captions.txt')).read_text(), words)
        edit['captions'] = {k: v for k, v in cap.items() if k != 'file'}
        edit['captions']['chunks'] = [{'s': c['s'], 'e': c['e'], 'words': c['words']} for c in chunks]

    overlays = [resolve_tree(o, res) for o in plan.get('overlays', [])]
    for o in overlays:
        if o['e'] <= o['s']:
            raise SystemExit(f"overlay {o['type']} ends before it starts: {o['s']} -> {o['e']}")
    # scenes are backdrops: below every same-z overlay that shares their time, whatever its start
    edit['overlays'] = sorted(overlays, key=lambda o: (o.get('z', 0), o['type'] != 'scene', o['s']))

    zooms = plan.get('zooms', [])
    if zooms == 'auto':
        zooms = auto_zooms(chunks, words, src_dur or duration, plan.get('zoomScale', 1.1)) if chunks else []
    else:
        zooms = resolve_tree(zooms, res)
    edit['zooms'] = zooms
    edit['scrim'] = resolve_tree(plan.get('scrim', []), res)

    sfx = resolve_tree(plan.get('sfx', []), res)
    if plan.get('sfxDefaults', True):
        for o in overlays:
            sfx += default_sfx(o)
    edit['sfx'] = sorted((s for s in sfx if s.get('name')), key=lambda s: s['t'])

    (proj / 'edit.json').write_text(json.dumps(edit, ensure_ascii=False, indent=1))
    n_words = sum(len(c['words']) for c in chunks)
    print(f"edit.json: {duration:.2f}s @ {fps}fps | {len(chunks)} caption chunks ({n_words} words) | "
          f"{len(overlays)} overlays | {len(edit['sfx'])} sfx | {len(zooms)} zooms")


if __name__ == '__main__':
    main()
