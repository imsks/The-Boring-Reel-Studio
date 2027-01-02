"""The studio: where everything lives, who it edits for (studio.json), project folders, and `reel doctor`."""
from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# --- where everything lives ----------------------------------------------------------------------------------------

ROOT = Path(os.environ.get('REEL_STUDIO_HOME') or Path(__file__).resolve().parent.parent).expanduser().resolve()
WORK = ROOT / 'work'  # one folder per reel: work/<snake_case_name>/
OUTPUT = ROOT / 'output'  # full-quality renders (never in git)
ASSETS = ROOT / 'assets'  # fonts, emoji, logos, textures (in git); sounds, music, models (downloaded)
STYLES = ROOT / 'styles'  # looks: "preset": "<name>" in plan.json
RENDERER = ROOT / 'renderer'  # the Remotion renderer (TypeScript)
OVERLAYS = RENDERER / 'src' / 'overlays'
VENDOR = ROOT / 'vendor'  # local AI engines for the voice and face clone
SAMPLES = ROOT / 'samples'  # reference reels saved as styles (private)
EXAMPLES = ROOT / 'examples'  # published copies of finished reels
LOGS = ROOT / 'logs'  # tokens and $ per reel
EVALS = ROOT / 'evals'  # model evals
PROFILE_FILE = ROOT / 'studio.json'  # who the studio edits for (private)
VOICES = ASSETS / 'voice'  # assets/voice/<name>/: voice profile + trained voice model (private)
CREATORS = ASSETS / 'creator'  # assets/creator/<name>/: clone training data (private)
VENV_PYTHON = ROOT / '.venv' / 'bin' / 'python'


class ReelError(Exception):
    """A problem the user or the agent can fix: the CLI prints it without a traceback."""


def rel(path) -> str:
    """Path relative to the studio when it is inside it (for messages and portable files)."""
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def load_json(path):
    return json.loads(Path(path).read_text())


def save_json(path, data, indent: int | None = 1, newline: bool = True, default=None) -> None:
    Path(path).write_text(json.dumps(data, indent=indent, ensure_ascii=False, default=default) + ('\n' if newline else ''))


# --- who the studio edits for: studio.json --------------------------------------------------------------------------

DEFAULTS: dict = {
    'creator': {
        'name': '',  # e.g. "Jane Doe"
        'handle': '',  # e.g. "@janedoe"
        'language': 'en',  # whisper code of the spoken language (hi = Hindi/Hinglish)
        'vocabulary': '',  # transcription hint: names and jargon, in the spoken script
    },
    'captions': {'script': 'as spoken', 'case': 'upper', 'words': [2, 4], 'highlights': 1},  # how captions read
    'brand': {'theme': 'default'},  # renderer theme + token overrides (accent, accentInk, display, body, ...)
    'style': {'default': 'talking-head', 'cta': 'Follow for more'},  # look when no reference is named; end-card CTA
    'clone': {'voice': '', 'face': ''},  # names under assets/voice/ and assets/creator/
    'transcriber': 'auto',  # auto | mlx-whisper (Apple Silicon) | faster-whisper (anywhere)
    'after_render': ['token-log'],  # hooks after a full render: token-log, publish-example, git-commit, git-push
    'notes': [],  # extra house rules for the agent, one line each
}
QUESTIONS = ('your name and @handle', 'the language you speak in your videos (and words whisper should know)',
             'how captions should read (e.g. "English", "romanized Hinglish, never Devanagari")',
             'a brand accent colour (hex) and your end-card call to action')


def merge(base: dict, over: dict) -> dict:
    """Deep merge: dicts merge key by key, anything else in `over` replaces."""
    out = copy.deepcopy(base)
    for k, v in over.items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


@dataclass
class Profile:
    data: dict
    exists: bool = False  # False = no studio.json yet: neutral defaults

    def get(self, dotted: str, default=None):
        node = self.data
        for k in dotted.split('.'):
            if not isinstance(node, dict) or k not in node:
                return default
            node = node[k]
        return node

    language = property(lambda self: self.get('creator.language') or 'en')
    vocabulary = property(lambda self: self.get('creator.vocabulary') or '')
    voice = property(lambda self: self.get('clone.voice') or '')
    face = property(lambda self: self.get('clone.face') or self.get('clone.voice') or '')
    default_style = property(lambda self: self.get('style.default') or 'talking-head')
    transcriber = property(lambda self: self.get('transcriber') or 'auto')
    after_render = property(lambda self: list(self.get('after_render') or []))

    @property
    def brand(self) -> tuple[str, dict]:
        """(theme name, token overrides for that theme)."""
        b = dict(self.get('brand') or {})
        return b.pop('theme', None) or 'default', b

    def require(self, value: str, what: str, flag: str) -> str:
        if not value:
            raise ReelError(f'no {what}: pass {flag} or set it in studio.json (reel init --help)')
        return value


def load_profile(path: Path | None = None) -> Profile:
    path = PROFILE_FILE if path is None else Path(path)
    return Profile(merge(DEFAULTS, load_json(path)), True) if path.exists() else Profile(copy.deepcopy(DEFAULTS))


def profile_summary(p: Profile) -> str:
    from .prepare import pick_transcriber_name

    try:
        asr = pick_transcriber_name(p.transcriber)
    except ReelError:
        asr = 'none installed'
    theme, tokens = p.brand
    who = ' '.join(x for x in (p.get('creator.name'), p.get('creator.handle')) if x) or '(not set)'
    words = p.get('captions.words') or [2, 4]
    lines = [] if p.exists else [
        'NO studio.json YET - neutral defaults. Before the first edit ask the creator, in one message: '
        + '; '.join(QUESTIONS) + '. Then run `./reel init --name ... --handle ... --language ... --captions "..." '
        '--accent "#..." --cta "..."`.']
    lines += [f'creator: {who} · speaks {p.language}' + (f' · vocabulary hint: {p.vocabulary}' if p.vocabulary else ''),
              f'captions: {p.get("captions.script")} · {p.get("captions.case")} case · {words[0]}-{words[1]} words per chunk'
              f' · max {p.get("captions.highlights")} *keyword*',
              f'look: {p.default_style} by default · CTA "{p.get("style.cta")}" · theme {theme}' + (f' {tokens}' if tokens else ''),
              f'clone: voice {p.voice or "-"} · face {p.face or "-"} · transcriber {asr}',
              f'after render: {", ".join(p.after_render) or "nothing"}',
              'looks ("preset" in plan.json; read styles/<name>.json before planning):']
    lines += [f'  {s.stem}: {load_json(s).get("use_when", "")}' for s in sorted(STYLES.glob('*.json'))]
    return '\n'.join(lines + [f'note: {n}' for n in p.get('notes') or []])


def profile_answers(*, name='', handle='', language='', vocabulary='', captions='', style='', cta='', accent='', voice='',
                    hooks=None) -> dict:
    """The `reel init` answers as a studio.json fragment; empty answers are left out."""
    answers = {'creator.name': name, 'creator.handle': handle if not handle or handle.startswith('@') else f'@{handle}',
               'creator.language': language, 'creator.vocabulary': vocabulary, 'captions.script': captions,
               'style.default': style, 'style.cta': cta, 'brand.accent': accent, 'clone.voice': voice, 'after_render': hooks}
    data: dict = {}
    for dotted, value in answers.items():
        if value in ('', None, []):
            continue
        *parents, leaf = dotted.split('.')
        node = data
        for k in parents:
            node = node.setdefault(k, {})
        node[leaf] = value
    return data


def init_profile(*, force=False, quiet=False, **answers) -> dict:
    if PROFILE_FILE.exists() and not force:
        raise ReelError('studio.json already exists - edit it, or pass --force to replace it')
    data = profile_answers(**answers)
    save_json(PROFILE_FILE, data)
    if not quiet:
        print(f'wrote {rel(PROFILE_FILE)}\n{profile_summary(load_profile())}')
    return data


def update_profile(**answers) -> dict:
    """Change some `reel init` answers in an existing studio.json, keeping everything else in it."""
    if not PROFILE_FILE.exists():
        raise ReelError('no studio.json yet - run reel init first')
    data = merge(load_json(PROFILE_FILE), profile_answers(**answers))
    save_json(PROFILE_FILE, data)
    return data


# --- projects -----------------------------------------------------------------------------------------------------------

EVAL_MARKER = 'eval.json'  # written into eval projects: no hooks, every storyboard round is kept


@dataclass(frozen=True)
class Project:
    """One reel in the making: work/<name>/ with its source media, transcript, plan, captions and renders."""
    dir: Path

    @classmethod
    def named(cls, name: str) -> Project:
        return cls((WORK / name).resolve())

    @classmethod
    def at(cls, where) -> Project:
        """`work/<name>`, an absolute path or just `<name>`; works from any directory."""
        p = Path(where).expanduser()
        for cand in (p, ROOT / p, WORK / p):
            if cand.is_dir():
                return cls(cand.resolve())
        raise ReelError(f'no project folder {where} (projects live in work/<name>/)')

    name = property(lambda self: self.dir.name)
    is_eval = property(lambda self: (self.dir / EVAL_MARKER).exists() or self.dir.name.startswith('eval_'))

    def __truediv__(self, name: str) -> Path:
        return self.dir / name

    def rel(self, name: str = '') -> str:
        return rel(self.dir / name if name else self.dir)

    def load(self, name: str, hint: str):
        if not (self.dir / name).exists():
            raise ReelError(f'{self.rel(name)} is missing - {hint}')
        return load_json(self.dir / name)

    def plan(self) -> dict:
        return self.load('plan.json', 'write the plan first (docs/COMPONENTS.md)')

    def words(self) -> list[dict]:
        return self.load('words.json', 'transcribe first (reel start)')

    def edit(self) -> dict:
        return self.load('edit.json', f'run reel storyboard {self.rel()}')

    def meta(self) -> dict:
        return load_json(self.dir / 'meta.json') if (self.dir / 'meta.json').exists() else {}


# --- reel doctor --------------------------------------------------------------------------------------------------------

def _first_line(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return (out.stdout or out.stderr).strip().splitlines()[0][:60]
    except (OSError, IndexError, subprocess.TimeoutExpired):
        return ''


def doctor() -> bool:
    """Print what is installed and what is missing (with the fix); True when editing works."""
    from .prepare import pick_transcriber_name

    try:
        asr, asr_fix = pick_transcriber_name(load_profile().transcriber), ''
    except ReelError as e:
        asr, asr_fix = '', str(e)
    sounds = len(list((ASSETS / 'sfx').glob('*.wav')))
    checks = [  # (name, ok, detail, fix, required)
        ('python', sys.version_info[:2] in ((3, 11), (3, 12)), sys.version.split()[0], 'make setup', True),
        ('ffmpeg', bool(shutil.which('ffmpeg') and shutil.which('ffprobe')), _first_line(['ffmpeg', '-version']),
         'install ffmpeg (macOS: brew install ffmpeg · Linux: apt install ffmpeg)', True),
        ('node', bool(shutil.which('npx')), _first_line(['node', '--version']), 'install Node.js 20+', True),
        ('renderer', (RENDERER / 'node_modules' / 'remotion').exists(), 'renderer/node_modules', 'make setup', True),
        ('assets', sounds > 10 and (ASSETS / 'fonts').exists(), f'{sounds} sounds', './reel assets', True),
        ('transcriber', bool(asr), asr or 'none', asr_fix, True),
        ('git-lfs', bool(_first_line(['git', 'lfs', 'version'])), 'videos in git', 'install git-lfs, then make setup', False),
        ('voice engine', (VENDOR / 'zonos3' / '.venv').exists(), 'cloned voiceovers (Apple Silicon)', 'make setup', False),
        ('clone engines', (VENDOR / 'applio' / '.venv').exists() and (VENDOR / 'latentsync' / '.venv').exists(),
         'voice training + lip-sync (Apple Silicon)', 'make setup', False),
        ('profile', PROFILE_FILE.exists(), 'studio.json', 'reel init --help (or let the agent ask you)', False),
    ]
    for name, ok, detail, fix, required in checks:
        print(f'{"✓" if ok else "✗" if required else "·"} {name:<14} {detail}' + ('' if ok else f'  -> {fix}'))
    missing = [c for c in checks if c[4] and not c[1]]
    print('ready to edit' if not missing else f'{len(missing)} required item(s) missing - run: make setup')
    return not missing
