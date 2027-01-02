"""Pre-publish best-practice checks. Required ones block publishing (with the user's confirm on top); the rest warn.

Title <= 60 chars · thumbnail exactly 1280x720 and < 2 MB with <= 4 words · a description hook in the first 150
chars · chapters from 0:00, >= 3 entries, each >= 10 s · end screen (manual) · captions · consent + facts ticked ·
Shorts link back to the long-form.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path

from ..studio import ROOT

TITLE_MAX = 60
THUMB_SIZE = (1280, 720)
THUMB_MAX_BYTES = 2 * 1024 * 1024
THUMB_MAX_WORDS = 4
HOOK_CHARS = 150
CHAPTER_MIN_S = 10
CHAPTERS_MIN = 3
CHAPTER_RE = re.compile(r'^\s*\(?((?:\d{1,2}:)?\d{1,2}:\d{2})\)?\s*[-–—:|]?\s*(.+?)\s*$')
LONG_LINK_RE = re.compile(r'https?://(?:www\.)?(?:youtu\.be/[\w-]{6,}|youtube\.com/watch\?v=[\w-]{6,})')


@dataclass
class Check:
    id: str
    label: str
    ok: bool
    required: bool
    detail: str = ''

    @property
    def level(self) -> str:
        return 'pass' if self.ok else 'fail' if self.required else 'warn'

    def as_dict(self) -> dict:
        return {**asdict(self), 'level': self.level}


def seconds(stamp: str) -> int:
    parts = [int(p) for p in stamp.split(':')]
    return sum(v * 60 ** i for i, v in enumerate(reversed(parts)))


def parse_chapters(text: str) -> list[tuple[int, str]]:
    out = []
    for line in (text or '').splitlines():
        m = CHAPTER_RE.match(line)
        if m:
            out.append((seconds(m.group(1)), m.group(2)))
    return out


def full_description(package: dict) -> str:
    """The description YouTube gets: the text + the chapters block (unless it is already in the text)."""
    desc = (package.get('description') or '').strip()
    chapters = (package.get('chapters') or '').strip()
    if chapters and not parse_chapters(desc):
        desc = f'{desc}\n\n{chapters}' if desc else chapters
    return desc


# --- single checks (pure) ------------------------------------------------------------------------------------------

def title_check(title: str) -> tuple[bool, str]:
    title = (title or '').strip()
    if not title:
        return False, 'no title chosen'
    return len(title) <= TITLE_MAX, f'{len(title)}/{TITLE_MAX} chars'


def thumbnail_file_check(path) -> tuple[bool, str]:
    if not path or not Path(path).is_file():
        return False, 'no thumbnail chosen'
    from PIL import Image

    size = Path(path).stat().st_size
    try:
        with Image.open(path) as im:
            w, h = im.size
    except OSError:
        return False, 'not an image'
    problems = ([f'{w}x{h}, needs {THUMB_SIZE[0]}x{THUMB_SIZE[1]}'] if (w, h) != THUMB_SIZE else []) + \
               ([f'{size / 1e6:.1f} MB, needs < 2 MB'] if size >= THUMB_MAX_BYTES else [])
    return not problems, '; '.join(problems) or f'{w}x{h}, {size / 1e6:.2f} MB'


def thumb_words(text: str) -> int:
    return len(re.sub(r'[*_]', ' ', text or '').split())


def thumbnail_words_check(text: str) -> tuple[bool, str]:
    n = thumb_words(text)
    return 0 < n <= THUMB_MAX_WORDS, f'{n} word(s) on the thumbnail (max {THUMB_MAX_WORDS})'


def hook_check(description: str) -> tuple[bool, str]:
    head = (description or '').strip()[:HOOK_CHARS]
    if not head:
        return False, 'no description'
    first = head.splitlines()[0].strip()
    if re.match(r'(https?://|#|\(?\d{1,2}:\d{2})', first):
        return False, 'the first line is a link/hashtag/timestamp - open with the promise of the video'
    text = re.sub(r'https?://\S+|#\w+', '', head)
    letters = len(re.sub(r'\s+', ' ', text).strip())
    return letters >= 40, f'hook: "{first[:70]}"' if letters >= 40 else 'the first 150 chars need a real sentence (40+ chars)'


NOTE_RE = re.compile(r'\[(?:unverified|todo|tbd|placeholder|add|insert|note|fill|link|url)[^\]]*\]|\b(?:TODO|TBD|lorem ipsum)\b|'
                     r'\b(?:none|nothing) (?:were|was) (?:kept|added)\b', re.I)


def notes_check(text: str) -> tuple[bool, str]:
    """AI drafts sometimes leave notes to the creator in the text; those must never be published."""
    m = NOTE_RE.search(text or '')
    return (not m, f'remove the note: "{m.group(0)[:60]}"' if m else 'no placeholders or notes')


def chapters_check(text: str, duration: float | None = None) -> tuple[bool, str]:
    ch = parse_chapters(text)
    if len(ch) < CHAPTERS_MIN:
        return False, f'{len(ch)} chapter(s), needs >= {CHAPTERS_MIN}'
    if ch[0][0] != 0:
        return False, 'the first chapter must start at 0:00'
    starts = [s for s, _ in ch] + ([duration] if duration else [])
    for (s, name), nxt in zip(ch, starts[1:]):
        if nxt - s < CHAPTER_MIN_S:
            return False, f'"{name}" is {nxt - s:.0f} s long, needs >= {CHAPTER_MIN_S} s (and chapters in order)'
    return True, f'{len(ch)} chapters'


def captions_present(project_dir: Path | None) -> bool:
    if not (project_dir and project_dir.is_dir()):
        return False
    return any(project_dir.glob('*.srt')) or any(project_dir.glob('*.vtt'))


def shorts_link_check(package: dict) -> tuple[bool, str]:
    text = f'{package.get("description") or ""}\n{package.get("pinned_comment") or ""}'
    m = LONG_LINK_RE.search(text)
    return bool(m), f'links to {m.group(0)}' if m else 'add the long-form link (youtu.be/...) to the description or pinned comment'


# --- all checks for one target ---------------------------------------------------------------------------------------

def evaluate(platform: str, *, package: dict, thumbnail: dict | None, checklist: dict, project_dir: Path | None = None,
             duration: float | None = None, fixed_links: str = '') -> list[Check]:
    checklist = checklist or {}
    out: list[Check] = []

    def add(id_, label, result, required=True):
        ok, detail = result
        out.append(Check(id_, label, bool(ok), required, detail))

    def ticked(key, label, required=True, extra_ok=False, why=''):
        add(key, label, (bool(checklist.get(key)) or extra_ok, why or ('ticked' if checklist.get(key) else 'not ticked yet')),
            required)

    youtube = platform.startswith('youtube')
    if youtube:
        add('title', f'Title <= {TITLE_MAX} chars', title_check(package.get('title', '')))
        add('hook', f'Description hook in the first {HOOK_CHARS} chars', hook_check(package.get('description', '')),
            required=platform == 'youtube_long')
        add('notes', 'No placeholders or notes ([LINK: ...], TODO) in the text',
            notes_check(f'{package.get("title") or ""}\n{full_description(package)}\n{package.get("pinned_comment") or ""}'))
    if platform == 'youtube_long' and fixed_links.strip():
        gone = [u for u in re.findall(r'https?://\S+', fixed_links) if u not in full_description(package)]
        add('fixed_links', 'Your links (Settings) are in the description',
            (not gone, f'missing {len(gone)}: use "+ Your links"' if gone else 'all there'), required=False)
    if platform == 'youtube_long':
        add('thumbnail', 'Thumbnail 1280x720, < 2 MB', thumbnail_file_check(thumbnail and thumbnail.get('path')))
        add('thumbnail_words', f'<= {THUMB_MAX_WORDS} words on the thumbnail',
            thumbnail_words_check(thumbnail.get('text', '')) if thumbnail else (False, 'no thumbnail chosen'))
        add('chapters', f'Chapters from 0:00, >= {CHAPTERS_MIN}, each >= {CHAPTER_MIN_S} s',
            chapters_check(full_description(package), duration))
        ticked('end_screen', 'End screen in the last 5-20 s (YouTube Studio)')
        ticked('title_promise', 'Title delivered in the first 60 s', required=False)
    if platform == 'youtube_short':
        add('shorts_link', 'Short links back to the long-form', shorts_link_check(package))
    has_file = captions_present(project_dir)
    ticked('captions', 'Captions uploaded or burned in', extra_ok=has_file,
           why='caption file in the project' if has_file and not checklist.get('captions') else '')
    ticked('consent', 'Consent of everyone on screen/audio')
    ticked('facts', 'Facts, numbers and names checked')
    return out


def blocking(checks: list[Check]) -> list[Check]:
    return [c for c in checks if c.required and not c.ok]


def target_checks(db, target_id: int, duration: float | None = None) -> list[Check]:
    """Gather everything a target's checks need from the store (and the project folder)."""
    t = db.target(target_id)
    item = db.item(t['item_id'])
    project_dir = (ROOT / item['project']).resolve() if item.get('project') else None
    if duration is None and t.get('file') and t['platform'] == 'youtube_long':
        f = ROOT / t['file']
        if f.is_file():
            try:
                from ..media import duration as probe_duration

                duration = probe_duration(f)
            except Exception:  # ffprobe missing or an unreadable file: chapters are checked without the end
                duration = None
    return evaluate(t['platform'], package=db.package(target_id), thumbnail=db.chosen_thumbnail(item['id']),
                    checklist=item.get('checklist') or {}, project_dir=project_dir, duration=duration,
                    fixed_links=db.settings().get('description_links') or '')


def format_checks(checks: list[Check]) -> str:
    marks = {'pass': 'PASS', 'fail': 'FAIL', 'warn': 'WARN'}
    return '\n'.join(f'{marks[c.level]:<4}  {c.label}: {c.detail}' for c in checks)
