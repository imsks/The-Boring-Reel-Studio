"""The Welcome screen and Settings → Profile: plain questions mapped onto the same studio.json answers as `reel init`
(studio.profile_answers / init_profile / update_profile). The form's own choices (which spoken language, the raw
jargon) are kept in the dashboard's settings so the form shows them back as typed.
"""
from __future__ import annotations

import re

from .. import studio
from ..studio import STYLES, ReelError, load_json, load_profile
from .db import DB

SPOKEN = {'english': 'English', 'hindi': 'Hindi', 'hinglish': 'Hinglish', 'other': 'Other'}
CAPTIONS = {'english': 'English', 'hinglish': 'romanized Hinglish (Latin script), never Devanagari'}
HINDI_HINT = 'नमस्ते दोस्तों, आज की वीडियो में'  # whisper keeps Hindi in Devanagari (not Urdu, not translated) with it
DEFAULT_ACCENT = '#C8F73E'


def looks() -> list[dict]:
    out = []
    for f in sorted(STYLES.glob('*.json')):
        try:
            d = load_json(f)
        except ValueError:
            continue
        out.append({'name': f.stem, 'label': d.get('label') or f.stem, 'use_when': d.get('use_when', '')})
    return out


def answers(body: dict, *, partial: bool = False) -> dict:
    """Form fields -> init_profile/update_profile keyword answers (validated)."""
    out: dict = {}
    if not partial or 'name' in body:
        name = (body.get('name') or '').strip()
        if not name:
            raise ReelError('your name, please')
        out['name'] = name
    if 'handle' in body:
        h = (body.get('handle') or '').strip()
        if h and not re.fullmatch(r'@?[\w.]{1,40}', h):
            raise ReelError('a handle looks like @yourname')
        out['handle'] = h
    if not partial or 'spoken' in body:
        spoken = body.get('spoken') or 'english'
        if spoken not in SPOKEN:
            raise ReelError('pick the language you speak')
        code = {'english': 'en', 'hindi': 'hi', 'hinglish': 'hi'}.get(spoken) or (body.get('language_code') or '').strip().lower()
        if not re.fullmatch(r'[a-z]{2,3}', code):
            raise ReelError('for "other", type the language code, e.g. es, fr, ta')
        out['language'] = code
        jargon = ' '.join((body.get('jargon') or '').split())
        out['vocabulary'] = f'{HINDI_HINT} {jargon}'.strip() if code == 'hi' else jargon
    if not partial or 'captions_in' in body:
        cap = body.get('captions_in') or 'english'
        if cap not in CAPTIONS:
            raise ReelError('captions in English or romanized Hinglish')
        out['captions'] = CAPTIONS[cap]
    if not partial or 'accent' in body:
        accent = (body.get('accent') or DEFAULT_ACCENT).strip()
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', accent):
            raise ReelError('the brand colour is a hex colour like #C8F73E')
        out['accent'] = accent.upper()
    if not partial or 'look' in body:
        look = body.get('look') or 'talking-head'
        if look not in {lk['name'] for lk in looks()}:
            raise ReelError(f'unknown look {look}')
        out['style'] = look
    if 'cta' in body:
        out['cta'] = (body.get('cta') or '').strip()
    return out


def form(db: DB) -> dict:
    """The profile as the form shows it."""
    p = load_profile()
    saved = db.state('profile_form', {}) or {}
    lang = p.language
    script = str(p.get('captions.script') or '')
    spoken = saved.get('spoken') or ('english' if lang == 'en' else 'hinglish' if lang == 'hi' and 'hinglish' in script.lower()
                                     else 'hindi' if lang == 'hi' else 'other')
    vocab = str(p.vocabulary or '')
    return {'exists': p.exists, 'name': p.get('creator.name') or '', 'handle': p.get('creator.handle') or '',
            'spoken': spoken, 'language_code': lang,
            'captions_in': 'hinglish' if 'hinglish' in script.lower() else 'english',
            'accent': (p.brand[1].get('accent') or DEFAULT_ACCENT), 'look': p.default_style, 'cta': p.get('style.cta') or '',
            'jargon': saved.get('jargon', vocab.replace(HINDI_HINT, '').strip()), 'looks': looks(),
            'spoken_choices': SPOKEN}


def _remember(db: DB, body: dict) -> None:
    saved = dict(db.state('profile_form', {}) or {})
    for k in ('spoken', 'jargon'):
        if k in body:
            saved[k] = ' '.join(str(body.get(k) or '').split())
    db.set_state('profile_form', saved)


def create(db: DB, body: dict) -> dict:
    data = studio.init_profile(quiet=True, **answers(body))
    _remember(db, body)
    return data


def update(db: DB, body: dict) -> dict:
    data = studio.update_profile(**answers(body, partial=True))
    _remember(db, body)
    return data
