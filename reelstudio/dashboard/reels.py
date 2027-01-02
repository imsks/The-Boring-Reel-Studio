"""Instagram reels from dropped raw videos, one status each, in plain words:

  new        Add details           the file is uploaded; waiting for the optional link / idea / account
  queued     Working… (#n in line) waiting for the one studio worker
  working    Working…              reel start -> (reel samples add <link>) -> the agent writes captions + plan -> storyboard
  canvas     Review the canvas     storyboard + what appears when + captions; Approve or Change… (a new round)
  rendering  Making the final video  reel render --approved (only after the user's Approve)
  ready      Ready                 video, Download, Mark as posted; the YouTube Short version is drafted (never uploaded)
  posted     Posted
  failed     Something went wrong  the log + Try again

One worker, one job at a time: transcription, the agent's edit and the render never run side by side.
"""
from __future__ import annotations

import re
import shutil
import sys
import threading
import time
from collections import deque
from datetime import date
from pathlib import Path

from ..studio import ROOT, WORK, ReelError
from . import links
from .agent import AgentRunner, Runner, build_command, change_prompt, edit_prompt, fix_prompt, package_prompt, subprocess_runner
from .db import DB, humanize

STATUS_WORDS = {'new': 'Add details', 'queued': 'Working…', 'working': 'Working…', 'canvas': 'Review the canvas',
                'rendering': 'Making the final video', 'ready': 'Ready', 'posted': 'Posted', 'failed': 'Something went wrong'}
VIDEO_EXT = {'.mp4', '.mov', '.m4v', '.webm', '.mkv'}
CHUNK = 1 << 20
AUTO_START_AFTER = 15 * 60  # Autopilot starts a dropped video nobody added details to after this long
STEP_TIMEOUT = {'start': 3 * 3600, 'render': 6 * 3600, 'default': 1800}


def slug(name: str, n: int = 30) -> str:
    s = re.sub(r'[^a-z0-9]+', '_', Path(name).stem.lower()).strip('_')[:n].strip('_')
    return s or 'video'


# --- dropping files ---------------------------------------------------------------------------------------------------

def new_reel(db: DB, filename: str, work: Path | None = None, today: date | None = None) -> tuple[dict, Path]:
    """A fresh work/ig_<yyyymmdd>_<slug>/raw/<file> destination + its reel row (status new)."""
    work = work or WORK
    ext = Path(filename).suffix.lower()
    if ext not in VIDEO_EXT:
        raise ReelError(f'{Path(filename).name}: not a video ({", ".join(sorted(VIDEO_EXT))})')
    base = f'ig_{(today or date.today()).strftime("%Y%m%d")}_{slug(filename)}'
    name, n = base, 1
    while (work / name).exists() or db.one('SELECT id FROM reels WHERE project = ?', [f'work/{name}']):
        n += 1
        name = f'{base}_{n}'
    raw_dir = work / name / 'raw'
    raw_dir.mkdir(parents=True)
    dest = raw_dir / f'{slug(filename, 60)}{ext}'
    rid = db.add_reel(f'work/{name}', f'work/{name}/raw/{dest.name}')
    return db.reel(rid), dest


def save_stream(src, length: int, dest: Path, chunk: int = CHUNK) -> int:
    """Copy exactly `length` bytes from a stream to `dest` in chunks (never the whole file in memory)."""
    part = dest.with_name(dest.name + '.part')
    left = length
    try:
        with open(part, 'wb') as f:
            while left > 0:
                data = src.read(min(chunk, left))
                if not data:
                    raise ReelError(f'the upload stopped after {(length - left) / 1e6:.0f} of {length / 1e6:.0f} MB')
                f.write(data)
                left -= len(data)
        part.replace(dest)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return length


def view(db: DB, reel: dict, worker: ReelWorker | None = None) -> dict:
    """A reel as the UI shows it: plain status words, queue position, links to its files."""
    from .server import media_url, safe_media_path

    r = dict(reel)
    r['status_words'] = STATUS_WORDS.get(r['status'], r['status'])
    pos = worker.position(r['id']) if worker else None
    if r['status'] == 'queued' and pos:
        r['status_words'] = f'Working… (#{pos} in line)'
    r['queue_position'] = pos
    r['log'] = (r.get('log') or '')[-4000:]
    for rd in r.get('rounds') or []:
        rd['storyboard_url'] = media_url(rd['storyboard']) if rd.get('storyboard') and safe_media_path(rd['storyboard']) else None
    r['output_url'] = media_url(r['output']) if r.get('output') and safe_media_path(r['output']) else None
    r['raw_name'] = Path(r.get('raw') or '').name
    return r


# --- the worker -------------------------------------------------------------------------------------------------------

class ReelWorker:
    def __init__(self, db: DB, *, runner: Runner = subprocess_runner, agent: AgentRunner | None = None, root: Path = ROOT):
        self.db, self.runner, self.agent, self.root = db, runner, agent, root
        self.queue: deque[tuple[int, str]] = deque()
        self.current: int | None = None
        self.cv = threading.Condition()
        self._thread: threading.Thread | None = None

    # --- queue ---
    def enqueue(self, reel_id: int, action: str, request: str = '', start: bool = True) -> dict:
        if action not in ('edit', 'change', 'render'):
            raise ReelError(f'unknown action {action}')
        with self.cv:
            if any(r == reel_id for r, _ in self.queue) or self.current == reel_id:
                raise ReelError('this reel is already being worked on')
            self.db.update_reel(reel_id, status='queued', action=action, request=request, error='',
                                step='Waiting for its turn')
            self.queue.append((reel_id, action))
            self.cv.notify()
        if start:
            self.start()
        return self.db.reel(reel_id)

    def position(self, reel_id: int) -> int | None:
        """0 = being worked on now, n = n-th in line, None = not queued."""
        with self.cv:
            if self.current == reel_id:
                return 0
            for i, (r, _) in enumerate(self.queue):
                if r == reel_id:
                    return i + 1 + (self.current is not None)
        return None

    def start(self) -> None:
        with self.cv:
            if self._thread and self._thread.is_alive():
                return
            self._thread = threading.Thread(target=self._loop, name='reel-worker', daemon=True)
            self._thread.start()

    def _loop(self) -> None:
        while True:
            with self.cv:
                while not self.queue:
                    self.cv.wait()
                reel_id, action = self.queue.popleft()
                self.current = reel_id
            try:
                self.process(reel_id, action)
            finally:
                with self.cv:
                    self.current = None

    def run_next(self) -> bool:
        """Tests / single-threaded use: process the first queued reel now."""
        with self.cv:
            if not self.queue:
                return False
            reel_id, action = self.queue.popleft()
        self.process(reel_id, action)
        return True

    def resume_after_restart(self) -> None:
        for r in self.db.reels():
            if r['status'] == 'queued' and r['action']:
                with self.cv:
                    self.queue.append((r['id'], r['action']))
            elif r['status'] in ('working', 'rendering'):
                self.db.update_reel(r['id'], status='failed', error='The studio restarted while this was running. '
                                    'Press Try again.')
        if self.queue:
            self.start()

    # --- steps ---
    def _log(self, reel_id: int, text: str) -> None:
        self.db.reel_log(reel_id, text)

    def _run(self, reel_id: int, cmd: list[str], what: str, timeout: float) -> tuple[int, str]:
        self.db.update_reel(reel_id, step=what)
        self._log(reel_id, f'\n== {what}\n$ {" ".join(cmd[:4])}{" ..." if len(cmd) > 4 else ""}\n')
        out: list[str] = []

        def on_output(text: str, stream: str) -> None:
            if stream == 'out':
                out.append(text)
            self._log(reel_id, text if stream == 'out' else f'[err] {text}')

        try:
            rc = self.runner(cmd, self.root, on_output, timeout)
        except FileNotFoundError as e:
            rc = 127
            self._log(reel_id, f'not found: {e}\n')
        return rc, ''.join(out)

    def reel_cmd(self, *args: str) -> list[str]:
        return [sys.executable, '-m', 'reelstudio', *args]

    def _agent(self, reel_id: int, prompt: str, project: str, what: str) -> str:
        template = self.db.settings()['edit_agent_command']
        cmd = build_command(template, prompt, self.root, project=self.root / project)
        rc, out = self._run(reel_id, cmd, what, float(self.db.settings().get('agent_timeout') or 1800))
        if rc != 0:
            raise ReelError(f'the AI editor stopped (exit {rc}); see the log')
        return out.strip()

    def _storyboard(self, reel_id: int, project: str) -> tuple[bool, str]:
        rc, out = self._run(reel_id, self.reel_cmd('storyboard', project, '--no-open'), 'Drawing the canvas',
                            STEP_TIMEOUT['default'])
        return rc == 0, out

    def _snapshot(self, reel_id: int, project: str, timeline: str, note: str, request: str) -> dict:
        d = self.root / project
        rounds = list(self.db.reel(reel_id)['rounds'] or [])
        n = len(rounds) + 1
        keep = d / 'canvas' / str(n)
        keep.mkdir(parents=True, exist_ok=True)
        for f in ('storyboard.jpg', 'captions.txt', 'plan.json'):
            if (d / f).exists():
                shutil.copy2(d / f, keep / f)
        captions = (d / 'captions.txt').read_text(errors='replace') if (d / 'captions.txt').exists() else ''
        rounds.append({'n': n, 'at': time.time(), 'request': request, 'storyboard': f'{project}/canvas/{n}/storyboard.jpg',
                       'timeline': timeline.strip()[-8000:], 'captions': captions[:20000], 'note': note[-4000:]})
        return self.db.update_reel(reel_id, rounds=rounds, status='canvas', step='', action='', request='')

    def process(self, reel_id: int, action: str) -> dict:
        r = self.db.reel(reel_id)
        status = 'rendering' if action == 'render' else 'working'
        self.db.update_reel(reel_id, status=status, error='')
        try:
            if action == 'edit':
                return self._edit(r)
            if action == 'change':
                return self._change(r)
            return self._render(r)
        except ReelError as e:
            self._log(reel_id, f'\nstopped: {e}\n')
            return self.db.update_reel(reel_id, status='failed', error=str(e), step='')
        except Exception as e:  # keep the worker alive
            self._log(reel_id, f'\nerror: {type(e).__name__}: {e}\n')
            return self.db.update_reel(reel_id, status='failed', error=f'{type(e).__name__}: {e}', step='')

    def _to_canvas(self, r: dict, note: str, request: str) -> dict:
        p = r['project']
        ok, timeline = self._storyboard(r['id'], p)
        if not ok:
            note = self._agent(r['id'], fix_prompt(p, timeline), p, 'Fixing the plan')
            ok, timeline = self._storyboard(r['id'], p)
            if not ok:
                raise ReelError('the storyboard still has errors after one fix; see the log, then Change… or Try again')
        if not (self.root / p / 'storyboard.jpg').exists():
            raise ReelError('no storyboard.jpg was made')
        return self._snapshot(r['id'], p, timeline, note, request)

    def _edit(self, r: dict) -> dict:
        p = r['project']
        d = self.root / p
        if not ((d / 'video.mp4').exists() and (d / 'words.txt').exists()):
            rc, _ = self._run(r['id'], self.reel_cmd('start', r['raw'], '--name', Path(p).name), 'Preparing the video '
                              '(clean sound, transcript)', STEP_TIMEOUT['start'])
            if rc != 0:
                raise ReelError('preparing the video failed; see the log')
        sample = r['sample']
        if r['reference'] and not sample:
            rc, out = self._run(r['id'], self.reel_cmd('samples', 'add', r['reference']), 'Saving the reference reel',
                                STEP_TIMEOUT['default'])
            m = re.search(r'samples/([\w.-]+)\.mp4', out)
            if rc == 0 and m:
                sample = m.group(1)
                self.db.update_reel(r['id'], sample=sample)
            else:
                self._log(r['id'], 'could not save the reference reel: editing in the default look\n')
        note = self._agent(r['id'], edit_prompt(p, account=r['account'], idea=r['idea'], sample=sample,
                                                reference=r['reference']), p, 'Editing (the AI writes captions + plan)')
        if not ((d / 'plan.json').exists() and (d / 'captions.txt').exists()):
            raise ReelError('the AI editor finished without plan.json + captions.txt; see the log')
        return self._to_canvas(r, note, '')

    def _change(self, r: dict) -> dict:
        request = r['request'].strip()
        if not request:
            raise ReelError('what should change?')
        note = self._agent(r['id'], change_prompt(r['project'], request), r['project'], 'Making your changes')
        return self._to_canvas(r, note, request)

    def _render(self, r: dict) -> dict:
        p = r['project']
        name = r['name'] or Path(p).name.replace('_', '-')
        rc, _ = self._run(r['id'], self.reel_cmd('render', p, '--name', name, '--approved'), 'Making the final video',
                          STEP_TIMEOUT['render'])
        out = f'output/{name}.mp4'
        if rc != 0 or not (self.root / out).exists():
            raise ReelError('the render failed; see the log')
        r = self.db.update_reel(r['id'], status='ready', step='', action='', name=name, output=out)
        return self._make_short(r)

    def _make_short(self, r: dict) -> dict:
        """Register the render as an Instagram post + a YouTube Short with a drafted title (upload waits for Approve)."""
        if r['item_id']:
            return r
        title = (r['idea'] or '').strip().splitlines()[0][:80] if r['idea'] else \
            humanize(re.sub(r'^ig_\d{8}_', '', Path(r['project']).name))
        iid = self.db.add_item(title, idea=r['idea'], project=r['project'], outputs=[r['output']], targets=[
            {'platform': 'instagram_reel', 'account': r['account'], 'status': 'Rendered', 'file': r['output']},
            {'platform': 'youtube_short', 'status': 'Rendered', 'file': r['output']}])
        r = self.db.update_reel(r['id'], item_id=iid)
        if self.agent:
            it = self.db.item(iid)
            short = next(t for t in it['targets'] if t['platform'] == 'youtube_short')
            self.agent.submit('package', package_prompt(it, short, self.db.package(short['id']),
                                                        links.prompt_block(links.catalog(self.db, iid, exclude_target=short['id']))),
                              item_id=iid, target_id=short['id'])
        return r


def mark_posted(db: DB, reel_id: int, url: str) -> dict:
    r = db.reel(reel_id)
    if r['status'] not in ('ready', 'posted'):
        raise ReelError('only a finished reel can be marked as posted')
    url = (url or '').strip()
    if not re.match(r'https?://', url):
        raise ReelError('paste the post link (https://www.instagram.com/reel/...)')
    if r['item_id']:
        ig = db.one("SELECT id FROM targets WHERE item_id = ? AND platform = 'instagram_reel'", [r['item_id']])
        if ig:
            db.mark_published(ig['id'], url)
    return db.update_reel(reel_id, status='posted', posted_url=url, posted_at=time.time())
