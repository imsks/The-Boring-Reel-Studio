"""`reel oss export <dest>`: the open-source copy of this studio as a fresh git repo (one commit, no history).

Public: code, renderer, docs, tests, the eval harness, the two public looks (styles/ + their reels in edited/) and the
committed assets (fonts, emoji, logos, textures + licences). Private: your other looks, published reels (examples/),
other creators' reels (samples/), projects (work/), logs, eval runs, studio.json, sounds/music (Mixkit forbids
redistribution - `reel assets` downloads them), engines and clone data. A fresh history means nothing private
survives in old commits or Git LFS objects. Nothing is pushed: you create the GitHub repo and push.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from .render import compact
from .studio import ROOT, ReelError

PUBLIC_STYLES = ('styles/talking-head.json', 'styles/faceless.json')
PUBLIC_ASSETS = ('assets/fonts/', 'assets/emoji/', 'assets/logos/', 'assets/textures/', 'assets/manifest.json',
                 'assets/LICENSES.md')
PRIVATE = ('samples/', 'examples/', 'work/', 'logs/', 'output/', 'vendor/', 'evals/runs/', 'evals/cases/',
           'evals/inputs/', 'evals/report.html', 'evals/README.md', 'evals/leaderboard.svg', 'evals/ratings.csv',
           'studio.json')
SETUP_LINE = re.compile(r'(git clone )\S+( the-boring-reel-studio)')  # the readme's one-line setup: point it at the public repo
SAMPLES_README = """# Style samples

Reels you like, saved with `reel samples add <url>` (Instagram, YouTube, TikTok, X). Each gets a contact sheet
(`<name>.jpg`) the agent reads instead of the video. Ask the agent to "edit it like samples/<name>.mp4" and it writes
a matching look in `styles/`. Other creators' reels are copyrighted: keep them as private references.

| sample | look | preset | source | length |
|---|---|---|---|---|
"""


def is_public(rel_path: str) -> bool:
    if rel_path.startswith('assets/'):
        return rel_path.startswith(PUBLIC_ASSETS)
    if rel_path.startswith('styles/'):
        return rel_path in PUBLIC_STYLES
    return not rel_path.startswith(PRIVATE)


def tracked() -> list[str]:
    out = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [p for p in out.split('\0') if p]


def export(dest: Path, url: str, force: bool = False, allow_dirty: bool = False) -> Path:
    dest = Path(dest).expanduser().resolve()
    if ROOT.is_relative_to(dest) or dest.is_relative_to(ROOT):
        raise ReelError('export to a new folder outside this studio')
    if dest.exists() and any(dest.iterdir()):
        if not force:
            raise ReelError(f'{dest} is not empty (--force replaces a previous export)')
        if not ((dest / '.git').is_dir() and (dest / 'reelstudio').is_dir()):
            raise ReelError(f'{dest} is not a previous export - pick an empty folder')
        shutil.rmtree(dest)
    dirty = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=ROOT, capture_output=True,
                           text=True).stdout.strip()
    if dirty and not allow_dirty:
        raise ReelError('uncommitted changes in tracked files - commit them first (or --allow-dirty)')
    files = [p for p in tracked() if is_public(p)]
    pointers = [p for p in files if p.startswith('edited/') and (ROOT / p).stat().st_size < 1024
                and (ROOT / p).read_bytes().startswith(b'version https://git-lfs')]
    if pointers:
        raise ReelError(f'{len(pointers)} video(s) are Git LFS pointers here, e.g. {pointers[0]} - run: git lfs pull')
    dest.mkdir(parents=True, exist_ok=True)
    for p in files:
        (dest / p).parent.mkdir(parents=True, exist_ok=True)
        if p.startswith('edited/') and p.endswith('.mp4'):  # light H.264 copies: every clone downloads them
            compact(ROOT / p, dest / p)
        else:
            shutil.copy2(ROOT / p, dest / p)
    (dest / 'samples').mkdir(exist_ok=True)
    (dest / 'samples' / 'README.md').write_text(SAMPLES_README)
    readme = dest / 'readme.md'
    readme.write_text(SETUP_LINE.sub(lambda m: m.group(1) + url.removesuffix('.git') + m.group(2), readme.read_text()))
    attributes = dest / '.gitattributes'
    attributes.write_text(attributes.read_text().rstrip('\n') + '\n# The example reels are small plain files: cloning this '
                          'repo never needs Git LFS (or its download quota)\nedited/*.mp4 -filter -diff -merge -text\n')
    git = lambda *a: subprocess.run(['git', *a], cwd=dest, check=True, capture_output=True, text=True)  # noqa: E731
    git('init', '-q', '-b', 'main')
    if shutil.which('git-lfs') or subprocess.run(['git', 'lfs', 'version'], capture_output=True).returncode == 0:
        git('lfs', 'install', '--local')
    git('add', '-A')
    git('commit', '-q', '-m', 'The Boring Reel Studio: open-source release')
    size = sum(f.stat().st_size for f in dest.rglob('*') if f.is_file() and '.git' not in f.parts) / 1e6
    print(f'exported {len(files)} files ({size:.0f} MB) -> {dest}\n'
          'next: create an empty public GitHub repo, then:\n'
          f'  cd {dest} && git remote add origin git@github.com:<you>/<repo>.git && git push -u origin main')
    return dest
