"""The plan: plan.json (+ preset + captions.txt + words.json) -> edit.json, the renderer's only input, plus checks.

  compile_project(project)  -> CompileResult (writes edit.json)    compile_plan(...) is the same, pure (no files)
  check(edit, catalog)      -> [Issue]: errors break the storyboard or render, warnings break house rules

Times are seconds or word references: "@12" = start of word 12, "@12e" = its end, "@12+0.3" with an offset; any key
s, e, at, t or ending in "At" may hold one. captions.txt: one chunk per line, "i0-i1 | text with *keyword*".
Overlay defaults (position, entrance, layout kind, sounds, docs) come from the overlay catalogue,
renderer/src/overlays/catalog.json (+ custom/catalog.json) - the renderer reads the same file.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from . import media
from .studio import OVERLAYS, ROOT, STYLES, Profile, Project, ReelError, load_json, load_profile, rel

# --- overlay catalogue -----------------------------------------------------------------------------------------------

BUILTIN = OVERLAYS / 'catalog.json'
CUSTOM = OVERLAYS / 'custom' / 'catalog.json'
KINDS = ('card', 'accent', 'fullscreen')


@dataclass(frozen=True)
class OverlayType:
    name: str
    group: str
    kind: str  # card: one at a time in the overlay zone · accent: may sit beside the head · fullscreen
    x: float | None
    y: float | None
    enter: str | None
    exit: str | None
    sfx: str | None  # entrance sound (assets/sfx/<name>.wav)
    gain: float
    cues: tuple  # per-item sounds: {"each": list key | "at": dotted time key, "sfx", "gain", "offset", "if"}
    props: str  # docs: key props
    sounds: str  # docs: per-item sounds beyond the entrance


@dataclass(frozen=True)
class Catalog:
    types: dict
    groups: dict

    def __contains__(self, name: str) -> bool:
        return name in self.types

    def get(self, name: str) -> OverlayType | None:
        return self.types.get(name)

    def kind(self, name: str) -> str:
        t = self.types.get(name)
        return t.kind if t else 'card'

    @property
    def fullscreen(self) -> set[str]:
        return {n for n, t in self.types.items() if t.kind == 'fullscreen'}

    @property
    def accents(self) -> set[str]:
        return {n for n, t in self.types.items() if t.kind == 'accent'}

    def default_y(self) -> dict[str, float]:
        return {n: t.y for n, t in self.types.items() if t.y is not None}


def _entry(name: str, e: dict, source: str) -> OverlayType:
    kind = e.get('kind', 'card')
    if kind not in KINDS:
        raise ReelError(f'{source}: overlay {name!r} has kind {kind!r} (one of {", ".join(KINDS)})')
    return OverlayType(name=name, group=e.get('group', 'custom'), kind=kind, x=e.get('x'), y=e.get('y'),
                       enter=e.get('enter'), exit=e.get('exit'), sfx=e.get('sfx'), gain=e.get('gain', 0) or 0,
                       cues=tuple(e.get('cues') or ()), props=e.get('props', ''), sounds=e.get('sounds', ''))


@cache
def load_catalog() -> Catalog:
    types, groups = {}, {}
    for path in (BUILTIN, CUSTOM):
        if not path.exists():
            continue
        data = load_json(path)
        groups.update(data.get('groups') or {})
        for name, e in (data.get('overlays') or {}).items():
            types[name] = _entry(name, e, rel(path))
    if 'custom' not in groups and any(t.group == 'custom' for t in types.values()):
        groups['custom'] = {'title': 'Custom components (`renderer/src/overlays/custom/`)', 'intro': ''}
    return Catalog(types, groups)


# --- errors ----------------------------------------------------------------------------------------------------------

class PlanError(ReelError):
    """plan.json / captions.txt cannot be compiled; `where` points at the offending key or line."""

    def __init__(self, message: str, where: str = ''):
        super().__init__(f'{where}: {message}' if where else message)
        self.where = where
        self.detail = message


# --- word references -------------------------------------------------------------------------------------------------

REF = re.compile(r'^@(\d+)(e?)([+-][\d.]+)?$')
TIME_KEYS = ('s', 'e', 'at', 't')


def is_time_key(key: str) -> bool:
    """s, e, at, t and any camelCase "...At" key (hlAt, citeAt, idsAt ...) hold times."""
    return key in TIME_KEYS or key.endswith('At')


def resolver(words: list[dict]):
    """-> res(value): word references become seconds on the edit timeline; numbers pass through."""
    def res(v, where: str = ''):
        if not isinstance(v, str):
            return v
        m = REF.match(v.strip())
        if not m:
            raise PlanError(f'bad time reference {v!r} - use seconds or "@12", "@12e", "@12+0.3"', where)
        i = int(m.group(1))
        if i >= len(words):
            raise PlanError(f'{v!r} points past the transcript: words.txt has words 0-{len(words) - 1}', where)
        w = words[i]
        return round((w['e'] if m.group(2) else w['s']) + float(m.group(3) or 0), 3)
    return res


def resolve_tree(node, res, where: str = ''):
    """Resolve every time key in a nested plan fragment; other values are copied as they are."""
    if isinstance(node, dict):
        return {k: (res(v, f'{where}.{k}'.lstrip('.')) if is_time_key(k) and isinstance(v, (str, int, float))
                    else resolve_tree(v, res, f'{where}.{k}'.lstrip('.')))
                for k, v in node.items()}
    if isinstance(node, list):
        return [resolve_tree(x, res, f'{where}[{i}]') for i, x in enumerate(node)]
    return node


# --- captions --------------------------------------------------------------------------------------------------------

def _rows(text: str, n_words: int):
    for n, ln in enumerate(text.splitlines(), 1):
        ln = ln.strip()
        if not ln or ln.startswith('#'):
            continue
        rng, _, cap = ln.partition('|')
        a, _, b = rng.strip().partition('-')
        try:
            i0, i1 = int(a), int(b or a)
        except ValueError:
            raise PlanError(f'expected "i0-i1 | text", got {ln[:60]!r}', f'captions line {n}') from None
        if not 0 <= i0 <= i1 or i0 >= n_words:  # an end past the transcript is clamped, as it always was
            raise PlanError(f'word range {i0}-{i1} is outside words.txt (0-{n_words - 1})', f'captions line {n}')
        yield i0, i1, cap.strip()


def parse_captions(text: str, words: list[dict]) -> list[dict]:
    chunks = []
    for i0, i1, cap in _rows(text, len(words)):
        speaker = None
        if cap.startswith('[') and ']' in cap[:6]:  # "[I] text" = a speaker tag (captions.speakers in the plan)
            speaker, cap = cap[1:cap.index(']')], cap[cap.index(']') + 1:].strip()
        toks, hl = [], False
        for raw in cap.split():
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
        chunks.append({'i0': i0, 'i1': i1, 's': s0, 'e': e0, **({'speaker': speaker} if speaker else {}),
                       'words': [{'w': t, 's': round(a, 3), 'e': round(b, 3), **({'hl': True} if h else {})}
                                 for (t, h), (a, b) in zip(toks, times)]})
    for n, c in enumerate(chunks):  # continuous captions through short gaps, hide in long pauses
        nxt = chunks[n + 1]['s'] if n + 1 < len(chunks) else None
        c['s'] = round(max(0.0, c['s'] - 0.04), 3)
        c['e'] = round(nxt - 0.04 if nxt is not None and nxt - c['e'] < 0.7 else c['e'] + 0.3, 3)
        if c['words']:
            c['words'][0]['s'] = max(c['words'][0]['s'], c['s'])
    return chunks


# --- zooms -----------------------------------------------------------------------------------------------------------

def auto_zooms(chunks: list[dict], words: list[dict], duration: float, scale: float = 1.1,
               min_len: float = 2.2) -> list[dict]:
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


# --- presets (looks) -------------------------------------------------------------------------------------------------

def preset_names() -> list[str]:
    return sorted(p.stem for p in STYLES.glob('*.json'))


def load_preset(name: str) -> dict:
    path = STYLES / f'{name}.json'
    if not path.exists():
        raise PlanError(f'unknown preset {name!r} - one of: {", ".join(preset_names())}', 'preset')
    return load_json(path)


def apply_preset(plan: dict) -> dict:
    """"preset": "<name>" -> the preset's plan defaults under the plan (the plan wins; dicts merge one level)."""
    name = plan.get('preset')
    if not name:
        return plan
    base = load_preset(name).get('plan', {})
    merged = {**base, **plan}
    for k, v in base.items():
        if isinstance(v, dict) and isinstance(plan.get(k), dict):
            merged[k] = {**v, **plan[k]}
    return merged


# --- labels ----------------------------------------------------------------------------------------------------------

LABEL_KEYS = ('label', 'text', 'headline', 'title', 'value', 'question', 'name', 'kicker')


def label(o: dict) -> str:
    """Short human label of an overlay for timelines and messages, e.g. 'stat 30 LAKH'."""
    text = next((str(o[k]) for k in LABEL_KEYS if o.get(k)), '')
    if not text and o.get('lines'):
        text = ' / '.join(map(str, o['lines']))
    return f'{o["type"]} {text}'.strip().replace('\n', ' ').replace('*', '')[:70]


# --- sound design ----------------------------------------------------------------------------------------------------

def _dig(node, dotted: str):
    for k in dotted.split('.'):
        if not isinstance(node, dict) or k not in node:
            return None
        node = node[k]
    return node


def _shift(v, offset: float):
    return v + offset if offset else v


def cue_sounds(o: dict, cues) -> list[dict]:
    """{"each": list key, "at": key (default "at"), "if": truthy key} or {"at": "dotted.time.key"} -> sfx entries."""
    out = []
    for c in cues:
        off = c.get('offset', 0)
        if 'each' in c:
            key = c.get('at', 'at')
            for it in o.get(c['each']) or []:
                if isinstance(it, dict) and key in it and (not c.get('if') or it.get(c['if'])):
                    out.append({'t': _shift(it[key], off), 'name': c['sfx'], 'gain': c['gain']})
        else:
            parent, _, key = c['at'].rpartition('.')
            node = _dig(o, parent) if parent else o
            if isinstance(node, dict) and key in node:
                out.append({'t': _shift(node[key], off), 'name': c['sfx'], 'gain': c['gain']})
    return out


def _checklist(o):
    return [{'t': it['at'] + 0.15, 'name': 'error' if it.get('state') == 'cross' else 'click_check',
             'gain': 0.4 if it.get('state') == 'cross' else 0.5} for it in o.get('items', []) if 'at' in it]


def _terminal(o):
    out = []
    for ln in o.get('lines', []):
        if 'at' in ln and ln.get('kind', 'cmd') == 'cmd':
            out.append({'t': ln['at'], 'name': 'typing', 'gain': 0.3, 'dur': round(len(ln['text']) / o.get('cps', 30), 2)})
        elif 'at' in ln and ln.get('kind') == 'ok':
            out.append({'t': ln['at'], 'name': 'ding', 'gain': 0.4})
    return out


def _comment(o):
    out = [{'t': o.get('at', o['s'] + 0.3), 'name': 'typing', 'gain': 0.3,
            'dur': round(len(o.get('text', 'LINK')) / o.get('cps', 8), 2)}]
    if 'at' in o.get('reply', {}):
        out.append({'t': o['reply']['at'], 'name': 'pop_message', 'gain': 0.45})
    return out


def _stat(o):
    return [{'t': o['s'] + 0.1, 'name': 'riser', 'gain': 0.18}] if o.get('countUp', True) else []


def _cnum(o):
    out = []
    if not o.get('scramble') and o.get('countUp', True):
        out.append({'t': o['s'] + 0.1, 'name': 'riser', 'gain': 0.16})
    if o.get('scramble'):
        out.append({'t': o['s'] + 0.1, 'name': 'glitch_quick', 'gain': 0.3})
    return out


def _tokens(o):
    out = [{'t': it.get('at', o['s'] + 0.15 + i * o.get('stagger', 0.1)), 'name': 'click', 'gain': 0.28}
           for i, it in enumerate(o.get('items', []))]
    if 'hlAt' in o:
        out.append({'t': o['hlAt'], 'name': 'ding', 'gain': 0.35})
    return out


def _chat(o):
    out = []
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
    return out


def _bars(o):
    out = [{'t': it['at'], 'name': 'swoosh_short', 'gain': 0.3} for it in o.get('items', []) if 'at' in it]
    lim = o.get('limit')
    if lim:
        for it in o.get('items', []):
            if 'at' in it and it['value'] > lim['value']:
                out.append({'t': round(it['at'] + 0.55 * o.get('fillDur', 1.1), 3), 'name': 'error', 'gain': 0.4})
    return out


def _endcard(o):
    return [{'t': o['s'] + 0.25 + 0.12 * len(o.get('items', [])), 'name': 'impact_intro', 'gain': 0.4}]


SPECIAL = {'checklist': _checklist, 'terminal': _terminal, 'comment': _comment, 'stat': _stat, 'cnum': _cnum,
           'tokens': _tokens, 'chat': _chat, 'bars': _bars, 'endcard': _endcard}


def overlay_sounds(o: dict, catalog: Catalog) -> list[dict]:
    """Entrance sound ("sfx": name | null and "sfxGain" override the catalogue) followed by per-item sounds."""
    spec = catalog.get(o['type'])
    name, gain = (spec.sfx, spec.gain) if spec else (None, 0)
    if 'sfx' in o:
        name = o['sfx']
        gain = o.get('sfxGain', gain or 0.45)
    out = [{'t': o['s'], 'name': name, 'gain': gain}] if name else []
    if spec:
        out += cue_sounds(o, spec.cues)
    special = SPECIAL.get(o['type'])
    return out + (special(o) if special else [])


# --- compile ---------------------------------------------------------------------------------------------------------

EDIT_KEYS = ('meta', 'theme', 'source', 'background', 'voice', 'progressBar', 'music')


@dataclass
class CompileResult:
    edit: dict
    chunks: list

    @property
    def summary(self) -> str:
        e = self.edit
        words = sum(len(c['words']) for c in self.chunks)
        return (f"edit.json: {e['duration']:.2f}s @ {e['fps']}fps | {len(self.chunks)} caption chunks ({words} words) | "
                f"{len(e['overlays'])} overlays | {len(e['sfx'])} sfx | {len(e['zooms'])} zooms")


def _voice_seconds(path: str) -> float:
    if not (ROOT / path).exists():
        raise PlanError(f'{path} not found - a faceless reel is as long as its voiceover: make it first '
                        '(reel voiceover / reel voice import)', 'voice')
    return media.duration(ROOT / path)


def compile_plan(plan: dict, words: list[dict], *, captions_text: str | None = None, meta: dict | None = None,
                 catalog: Catalog | None = None, brand: tuple[str, dict] | None = None,
                 voice_seconds: Callable[[str], float] = _voice_seconds) -> CompileResult:
    """Pure: a preset-merged plan plus transcript -> edit. `brand` = (theme, token overrides) from the profile."""
    meta = meta or {}
    catalog = catalog or load_catalog()
    res = resolver(words)
    fps = plan.get('fps', meta.get('fps', 30))
    src_dur = meta.get('duration') or plan.get('sourceDuration')
    base = src_dur
    if not base and plan.get('voice'):  # faceless: the timeline is the voiceover's length
        base = voice_seconds(plan['voice'])
    duration = round(plan.get('duration') or (base or 0) + plan.get('tail', 0), 3)

    edit = {k: plan[k] for k in EDIT_KEYS if k in plan}
    if plan.get('source'):  # framed camera keys may be cued to words ("t": "@12")
        edit['source'] = resolve_tree(plan['source'], res, 'source')
    if plan.get('face'):
        edit['face'] = resolve_tree(plan['face'], res, 'face')
    edit.update({'fps': fps, 'width': plan.get('width', 1080), 'height': plan.get('height', 1920), 'duration': duration})
    if src_dur:
        edit['sourceDuration'] = src_dur

    cap = plan.get('captions')
    chunks = []
    if cap:
        if captions_text is None:
            raise PlanError(f'{cap.get("file", "captions.txt")} is missing', 'captions')
        chunks = parse_captions(captions_text, words)
        edit['captions'] = {k: v for k, v in cap.items() if k != 'file'}
        edit['captions']['chunks'] = [{'s': c['s'], 'e': c['e'], 'words': c['words'],
                                       **({'speaker': c['speaker']} if 'speaker' in c else {})} for c in chunks]

    overlays = [resolve_tree(o, res, f'overlays[{i}]') for i, o in enumerate(plan.get('overlays', []))]
    for i, o in enumerate(overlays):
        if 'type' not in o or 's' not in o or 'e' not in o:
            raise PlanError('every overlay needs "type", "s" and "e"', f'overlays[{i}]')
        if o['e'] <= o['s']:
            raise PlanError(f"{o['type']} ends before it starts: {o['s']} -> {o['e']}", f'overlays[{i}]')
    # scenes are backdrops: below every same-z overlay that shares their time, whatever its start
    edit['overlays'] = sorted(overlays, key=lambda o: (o.get('z', 0), o['type'] != 'scene', o['s']))

    zooms = plan.get('zooms', [])
    if zooms == 'auto':
        zooms = auto_zooms(chunks, words, src_dur or duration, plan.get('zoomScale', 1.1)) if chunks else []
    else:
        zooms = resolve_tree(zooms, res, 'zooms')
    edit['zooms'] = zooms
    edit['scrim'] = resolve_tree(plan.get('scrim', []), res, 'scrim')

    sfx = resolve_tree(plan.get('sfx', []), res, 'sfx')
    if plan.get('sfxDefaults', True):
        for o in overlays:
            sfx += overlay_sounds(o, catalog)
    edit['sfx'] = sorted((s for s in sfx if s.get('name')), key=lambda s: s['t'])

    if brand:  # the creator's theme when the plan and its preset set none; their tokens restyle that theme only
        theme, tokens = brand
        edit.setdefault('theme', theme)
        if tokens and edit['theme'] == theme:
            edit['brand'] = dict(tokens)
    return CompileResult(edit, chunks)


def compile_project(project: Project, studio: Profile | None = None, *, write: bool = True,
                    catalog: Catalog | None = None) -> CompileResult:
    """Compile work/<project>/plan.json and (by default) write edit.json next to it."""
    plan = apply_preset(project.plan())
    cap = plan.get('captions')
    captions_text = None
    if cap:
        path = project / cap.get('file', 'captions.txt')
        if not path.exists():
            raise ReelError(f'{project.rel(cap.get("file", "captions.txt"))} is missing - write the captions first')
        captions_text = path.read_text()
    studio = studio or load_profile()
    result = compile_plan(plan, project.words(), captions_text=captions_text, meta=project.meta(), catalog=catalog,
                          brand=studio.brand)
    if write:
        (project / 'edit.json').write_text(json.dumps(result.edit, ensure_ascii=False, indent=1))
    return result


# --- checks ----------------------------------------------------------------------------------------------------------

SAFE_Y = (0.06, 0.86)  # centres outside this band sit under Instagram's top bar or bottom buttons
SAME_ZONE = 0.06  # cards whose centres are this close (fraction of height) occupy the same spot; stacked cards are fine
MAX_OVERLAP = 0.2  # seconds two cards in one zone may overlap (one ends as the next pops)
EMOJI_KEYS = ('emoji', 'titleEmoji')
FILE_KEYS = {'image': ('src',), 'broll': ('src',), 'news': ('image', 'texture')}


@dataclass(frozen=True)
class Issue:
    level: str  # error | warning
    where: str
    message: str

    def __str__(self) -> str:
        return f'{self.level}: {self.where}: {self.message}' if self.where else f'{self.level}: {self.message}'


def side(o: dict) -> bool:
    """Placed beside the head (left/right) rather than in the centred overlay zone."""
    return abs((0.5 if o.get('x') is None else o['x']) - 0.5) > 0.15


def _at(o: dict) -> str:
    return f'{label(o)} ({o["s"]:.1f}-{o["e"]:.1f}s)'


def _walk(node, keys):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in keys and isinstance(v, str) and v:
                yield v
            else:
                yield from _walk(v, keys)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v, keys)


def _overlap_issues(edit: dict, catalog: Catalog) -> list[Issue]:
    cards = sorted((o for o in edit.get('overlays', []) if o['type'] in catalog and catalog.kind(o['type']) == 'card'
                    and not side(o)), key=lambda o: o['s'])
    out = []
    for i, a in enumerate(cards):
        ya = a.get('y', catalog.get(a['type']).y) or 0.22
        for b in cards[i + 1:]:
            if b['s'] >= a['e']:
                break
            yb = b.get('y', catalog.get(b['type']).y) or 0.22
            if abs(ya - yb) < SAME_ZONE and a['e'] - b['s'] > MAX_OVERLAP and b['e'] > a['s']:
                out.append(Issue('warning', _at(b), f'overlaps {_at(a)} by {a["e"] - b["s"]:.2f}s in the same spot - end '
                                                    f'the first at {b["s"]:.2f}s or move one (one card at a time)'))
    return out


def _asset_issues(edit: dict, root: Path) -> list[Issue]:
    assets = root / 'assets'
    if not (assets / 'sfx').exists():
        return [Issue('error', 'assets', 'sounds and music are not downloaded yet - run: reel assets')]
    out = []
    missing_sfx = sorted({s['name'] for s in edit.get('sfx', []) if not (assets / 'sfx' / f'{s["name"]}.wav').exists()})
    if missing_sfx:
        out.append(Issue('error', 'sfx', f'unknown sound(s) {", ".join(missing_sfx)} - names are in assets/manifest.json'))
    music = edit.get('music')
    if music:
        src = root / music['src'] if music.get('src') else assets / 'music' / f'{music.get("name")}.mp3'
        if not src.exists():
            out.append(Issue('error', 'music', f'{rel(src)} not found - names are in assets/manifest.json'))
    for o in edit.get('overlays', []):
        names = list(_walk(o, EMOJI_KEYS)) + ([o['name']] if o['type'] == 'sticker' and o.get('name') else [])
        for name in dict.fromkeys(names):
            if not (assets / 'emoji' / f'{name}.png').exists():
                out.append(Issue('error', _at(o), f'no emoji {name!r} (assets/manifest.json lists them)'))
        for key in FILE_KEYS.get(o['type'], ()):
            if isinstance(o.get(key), str) and not (root / o[key]).exists():
                out.append(Issue('error', _at(o), f'{key} {o[key]} not found (paths are relative to the studio root)'))
    for what, path in (('source.video', (edit.get('source') or {}).get('video')), ('voice', edit.get('voice')),
                       ('face.video', (edit.get('face') or {}).get('video'))):
        if path and not (root / path).exists():
            out.append(Issue('error', what, f'{path} not found'))
    return out


def check(edit: dict, catalog: Catalog, root: Path | None = None) -> list[Issue]:
    root = ROOT if root is None else root
    out = []
    for o in edit.get('overlays', []):
        spec = catalog.get(o['type'])
        if not spec:
            out.append(Issue('error', _at(o), f'unknown overlay type {o["type"]!r} (docs/COMPONENTS.md lists them)'))
            continue
        y = o.get('y', spec.y)
        if spec.kind != 'fullscreen' and y is not None and not SAFE_Y[0] <= y <= SAFE_Y[1]:
            out.append(Issue('warning', _at(o), f'centre y={y} is under Instagram\'s buttons (keep {SAFE_Y[0]}-{SAFE_Y[1]})'))
        if o['s'] >= edit.get('duration', 1e9):
            out.append(Issue('warning', _at(o), f'starts after the reel ends ({edit["duration"]:.1f}s)'))
    cy = (edit.get('captions') or {}).get('y')
    if cy is not None and not SAFE_Y[0] <= cy <= SAFE_Y[1]:
        out.append(Issue('warning', 'captions', f'y={cy} is under Instagram\'s buttons (keep {SAFE_Y[0]}-{SAFE_Y[1]})'))
    return out + _overlap_issues(edit, catalog) + _asset_issues(edit, root)


# --- generated docs (reel docs) --------------------------------------------------------------------------------------

COMPONENTS = ROOT / 'docs' / 'COMPONENTS.md'
BLOCK = re.compile(r'(<!-- catalog:start -->\n)(.*?)(<!-- catalog:end -->)', re.S)


def fmt_y(y: float | None) -> str:
    if y is None:
        return '-'
    s = f'{y:.3f}'.rstrip('0')
    if len(s.split('.')[1]) < 2:
        s += '0' * (2 - len(s.split('.')[1]))
    return s.lstrip('0') if y < 1 else s


def docs_column(t: OverlayType) -> str:
    where = 'full screen' if t.kind == 'fullscreen' else fmt_y(t.y)
    sounds = ' + '.join(x for x in (t.sfx, t.sounds) if x) or 'none'
    return f'{where} / {t.enter or "pop"} / {sounds}'


def docs_tables(cat: Catalog) -> str:
    out = []
    for gid, group in cat.groups.items():
        types = [t for t in cat.types.values() if t.group == gid]
        if not types:
            continue
        if group.get('title'):
            out.append(f'### {group["title"]}\n')
        if group.get('intro'):
            out.append(group['intro'] + '\n')
        out.append('| type | key props (defaults) | default y / enter / sfx |\n|---|---|---|')
        out += [f'| `{t.name}` | {t.props} | {docs_column(t)} |' for t in types]
        out.append('')
    return '\n'.join(out)


def render_docs(text: str, cat: Catalog) -> str:
    if not BLOCK.search(text):
        raise ReelError(f'{rel(COMPONENTS)} has no <!-- catalog:start --> / <!-- catalog:end --> block')
    return BLOCK.sub(lambda m: m.group(1) + docs_tables(cat) + m.group(3), text)


def update_docs(check: bool = False, path: Path = COMPONENTS) -> bool:
    """Rewrite the tables; with check=True only report whether they are current. -> True when up to date."""
    text = path.read_text()
    new = render_docs(text, load_catalog())
    if new == text:
        return True
    if check:
        return False
    path.write_text(new)
    print(f'updated {rel(path)}')
    return True
