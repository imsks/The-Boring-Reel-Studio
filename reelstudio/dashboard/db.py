"""The dashboard's store: one SQLite file (~/.config/reelstudio/studio.db, the folder overridable with REEL_HOME).

An item = one idea/video; it has targets (youtube_long, youtube_short, instagram_reel + account), each with its own
pipeline status, package (titles, description, chapters, tags, pinned comment), metrics and tasks. Jobs are background
runs (agent drafts, uploads, renders) with a log and a draft the user approves before anything is applied.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path

from ..studio import OUTPUT, WORK, ReelError, load_json

STATUSES = ['Idea', 'Script/Record', 'Editing', 'Storyboard', 'Rendered', 'Packaged', 'Scheduled', 'Published', 'Reviewed']
PLATFORMS = {'youtube_long': 'YouTube long-form', 'youtube_short': 'YouTube Short', 'instagram_reel': 'Instagram Reel'}
CHECKLIST = {  # manual ticks on the item page; checks.py decides which are required per platform
    'consent': 'Everyone on screen/audio agreed to be published (or is anonymised)',
    'facts': 'Facts, numbers, names and quotes verified; confidential info removed',
    'captions': 'Captions uploaded or burned in',
    'end_screen': 'End screen added in YouTube Studio (last 5-20 s)',
    'title_promise': 'The title is delivered in the first 60 s',
}
POST_PUBLISH = [  # (hours after publishing, task)
    (24, 'First day: check views + CTR, reply to every comment'),
    (48, 'CTR below 3%? Swap the thumbnail (Test & Compare in YouTube Studio)'),
    (24 * 7, 'One week: review the retention drops, write one lesson, move the item to Reviewed'),
]
EDIT_AGENT_COMMAND = [  # the Instagram edit job: may write only inside its own work/<project>/ (and styles/ for a new look)
    'copilot', '-p', '{prompt}', '-s', '--no-color', '--no-ask-user', '--allow-tool', 'read',
    '--allow-tool', 'write({project}/**)', '--allow-tool', 'write({root}/styles/**)', '--allow-tool', 'shell(./reel:*)',
    '--allow-tool', 'url', '--deny-tool', 'shell(git push)', '--deny-tool', 'shell(git commit)']
DEFAULT_SETTINGS: dict = {
    'autopilot': True,  # background work: sync, reply drafts, weekly review + ideas, dropped videos up to the canvas
    'comment_replies': 'auto_simple',  # draft = every reply waits for Approve; auto_simple = short thanks/praise auto-post
    # {prompt} = the job prompt, {root} = the studio folder. Any agent CLI works: claude -p {prompt}, codex exec ...,
    # gemini -p {prompt}. Writes are denied: the agent only returns a draft; the dashboard applies it after approval.
    'agent_command': ['copilot', '-p', '{prompt}', '-s', '--no-color', '--no-ask-user', '--allow-tool', 'read',
                      '--allow-tool', 'shell(./reel:*)', '--allow-tool', 'url', '--deny-tool', 'write',
                      '--deny-tool', 'shell(git push)'],
    'edit_agent_command': EDIT_AGENT_COMMAND,
    'agent_timeout': 1800,
    'idea_topics': [],  # what Ideas researches on YouTube (empty = your channel's recent titles)
    'instagram_accounts': ['@theboringfounder', '@theboringeducation', '@liveinterviewswithsachin'],
    'cadence': {'youtube_long': 1, 'youtube_short': 5, 'instagram_reel': 5},  # per week
    'thumbnail': {'at': 5.0, 'stamp': '', 'side': 'left', 'accent': '#C8F73E', 'ink': '#0E0E0E'},
    'youtube': {'category': '27', 'privacy': 'private', 'playlist': '', 'language': 'en'},
    # pasted at the end of every long-video description (the packager is told to; the checks warn when it is missing)
    'description_links': 'FOLLOW ON INSTAGRAM:\n@theboringeducation — https://www.instagram.com/theboringeducation\n'
                         '@theboringfounder — https://www.instagram.com/theboringfounder',
}
JSON_COLS = {'outputs', 'checklist', 'titles', 'tags', 'data', 'command', 'result', 'value', 'rounds'}
SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, idea TEXT DEFAULT '', pillar TEXT DEFAULT '', project TEXT DEFAULT '',
  source TEXT DEFAULT '', outputs TEXT DEFAULT '[]', blueprint TEXT DEFAULT '', research TEXT DEFAULT '',
  checklist TEXT DEFAULT '{}', created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS targets (
  id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE, platform TEXT NOT NULL,
  account TEXT DEFAULT '', status TEXT DEFAULT 'Idea', file TEXT DEFAULT '', url TEXT DEFAULT '',
  external_id TEXT DEFAULT '', scheduled_at TEXT DEFAULT '', published_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS packages (
  target_id INTEGER PRIMARY KEY REFERENCES targets(id) ON DELETE CASCADE, titles TEXT DEFAULT '[]', title TEXT DEFAULT '',
  description TEXT DEFAULT '', chapters TEXT DEFAULT '', tags TEXT DEFAULT '[]', pinned_comment TEXT DEFAULT '',
  updated_at REAL);
CREATE TABLE IF NOT EXISTS thumbnails (
  id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE, path TEXT, at REAL,
  text TEXT, stamp TEXT, width INTEGER, height INTEGER, bytes INTEGER, chosen INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS metrics (
  id INTEGER PRIMARY KEY, target_id INTEGER NOT NULL REFERENCES targets(id) ON DELETE CASCADE, source TEXT,
  data TEXT, captured_at REAL);
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY, key TEXT UNIQUE, kind TEXT DEFAULT '', title TEXT, item_id INTEGER, target_id INTEGER,
  due_at REAL, done INTEGER DEFAULT 0, created_at REAL);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY, kind TEXT, item_id INTEGER, target_id INTEGER, prompt TEXT DEFAULT '', command TEXT DEFAULT '[]',
  status TEXT DEFAULT 'queued', log TEXT DEFAULT '', draft TEXT DEFAULT '', result TEXT DEFAULT '{}',
  created_at REAL, started_at REAL, finished_at REAL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS videos (video_id TEXT PRIMARY KEY, data TEXT DEFAULT '{}', updated_at REAL);
CREATE TABLE IF NOT EXISTS quota (day TEXT PRIMARY KEY, units INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS reels (
  id INTEGER PRIMARY KEY, project TEXT UNIQUE, raw TEXT DEFAULT '', account TEXT DEFAULT '', reference TEXT DEFAULT '',
  idea TEXT DEFAULT '', status TEXT DEFAULT 'new', step TEXT DEFAULT '', action TEXT DEFAULT '', request TEXT DEFAULT '',
  name TEXT DEFAULT '', output TEXT DEFAULT '', item_id INTEGER, sample TEXT DEFAULT '', rounds TEXT DEFAULT '[]',
  log TEXT DEFAULT '', error TEXT DEFAULT '', posted_url TEXT DEFAULT '', posted_at REAL, created_at REAL, updated_at REAL);
CREATE TABLE IF NOT EXISTS comments (
  id TEXT PRIMARY KEY, video_id TEXT, video_title TEXT DEFAULT '', author TEXT DEFAULT '', text TEXT DEFAULT '',
  published_at TEXT DEFAULT '', status TEXT DEFAULT 'new', draft TEXT DEFAULT '', rule TEXT DEFAULT '',
  agent_simple INTEGER, reply_id TEXT DEFAULT '', auto INTEGER DEFAULT 0, note TEXT DEFAULT '', posted_at REAL,
  updated_at REAL);
"""
MAX_LOG = 200_000


def home() -> Path:
    """~/.config/reelstudio (REEL_HOME overrides): the database, tokens, logs; private (0700)."""
    h = Path(os.environ.get('REEL_HOME') or Path.home() / '.config' / 'reelstudio').expanduser()
    h.mkdir(parents=True, exist_ok=True)
    try:
        h.chmod(0o700)
    except OSError:
        pass
    return h


def now() -> float:
    return time.time()


def _row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS & d.keys():
        if isinstance(d[k], str):
            try:
                d[k] = json.loads(d[k]) if d[k] else None
            except ValueError:
                pass
    return d


def _enc(v):
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v


class DB:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path) if path else home() / 'studio.db'
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=10)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.execute('PRAGMA foreign_keys=ON')
            self.conn.execute('PRAGMA journal_mode=WAL')
            self.conn.executescript(SCHEMA)
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    # --- low level ---
    def q(self, sql: str, args=()) -> list[dict]:
        with self.lock:
            return [_row(r) for r in self.conn.execute(sql, tuple(_enc(a) for a in args)).fetchall()]

    def one(self, sql: str, args=()) -> dict | None:
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def x(self, sql: str, args=()) -> int:
        with self.lock:
            return self.conn.execute(sql, tuple(_enc(a) for a in args)).lastrowid

    def _update(self, table: str, key: str, id_, fields: dict, allowed: set[str], stamp: bool = True) -> None:
        bad = set(fields) - allowed
        if bad:
            raise ReelError(f'cannot change {", ".join(sorted(bad))} on {table}')
        if stamp:
            fields = {**fields, 'updated_at': now()}
        if fields:
            sets = ', '.join(f'{k} = ?' for k in fields)
            self.x(f'UPDATE {table} SET {sets} WHERE {key} = ?', [*fields.values(), id_])

    # --- items ---
    ITEM_FIELDS = {'title', 'idea', 'pillar', 'project', 'source', 'outputs', 'blueprint', 'research', 'checklist'}

    def add_item(self, title: str, *, targets=(), **fields) -> int:
        if not title.strip():
            raise ReelError('an item needs a title')
        fields = {k: v for k, v in fields.items() if v is not None}
        self._check_fields(fields, self.ITEM_FIELDS)
        cols = ['title', 'created_at', 'updated_at', *fields]
        t = now()
        iid = self.x(f'INSERT INTO items ({", ".join(cols)}) VALUES ({", ".join("?" * len(cols))})',
                     [title.strip(), t, t, *fields.values()])
        for tg in targets:
            tg = {'platform': tg} if isinstance(tg, str) else dict(tg)
            self.add_target(iid, **tg)
        return iid

    @staticmethod
    def _check_fields(fields, allowed):
        bad = set(fields) - allowed
        if bad:
            raise ReelError(f'unknown field(s): {", ".join(sorted(bad))}')

    def item(self, item_id: int) -> dict:
        it = self.one('SELECT * FROM items WHERE id = ?', [item_id])
        if not it:
            raise ReelError(f'no item {item_id}')
        it['targets'] = self.q('SELECT * FROM targets WHERE item_id = ? ORDER BY id', [item_id])
        return it

    def items(self) -> list[dict]:
        targets: dict[int, list] = {}
        for t in self.q('SELECT * FROM targets ORDER BY id'):
            targets.setdefault(t['item_id'], []).append(t)
        return [{**it, 'targets': targets.get(it['id'], [])} for it in self.q('SELECT * FROM items ORDER BY id DESC')]

    def update_item(self, item_id: int, **fields) -> dict:
        self.item(item_id)
        self._update('items', 'id', item_id, fields, self.ITEM_FIELDS)
        return self.item(item_id)

    def delete_item(self, item_id: int) -> None:
        self.x('DELETE FROM items WHERE id = ?', [item_id])

    def set_check(self, item_id: int, key: str, value: bool) -> dict:
        if key not in CHECKLIST:
            raise ReelError(f'unknown checklist item {key}')
        cl = dict(self.item(item_id)['checklist'] or {})
        cl[key] = bool(value)
        return self.update_item(item_id, checklist=cl)

    # --- targets + the pipeline ---
    TARGET_FIELDS = {'account', 'file', 'url', 'external_id', 'scheduled_at', 'published_at'}

    def add_target(self, item_id: int, platform: str, account: str = '', status: str = 'Idea', file: str = '') -> int:
        if platform not in PLATFORMS:
            raise ReelError(f'unknown platform {platform} (one of {", ".join(PLATFORMS)})')
        if status not in STATUSES:
            raise ReelError(f'unknown status {status}')
        tid = self.x('INSERT INTO targets (item_id, platform, account, status, file, updated_at) VALUES (?, ?, ?, ?, ?, ?)',
                     [item_id, platform, account, status, file, now()])
        self.x('INSERT INTO packages (target_id, updated_at) VALUES (?, ?)', [tid, now()])
        return tid

    def target(self, target_id: int) -> dict:
        t = self.one('SELECT * FROM targets WHERE id = ?', [target_id])
        if not t:
            raise ReelError(f'no target {target_id}')
        return t

    def find_target(self, item_id: int, platform: str) -> dict:
        t = self.one('SELECT * FROM targets WHERE item_id = ? AND platform = ? ORDER BY id LIMIT 1', [item_id, platform])
        if not t:
            raise ReelError(f'item {item_id} has no {platform} target (add it on the item page)')
        return t

    def update_target(self, target_id: int, **fields) -> dict:
        self.target(target_id)
        self._update('targets', 'id', target_id, fields, self.TARGET_FIELDS)
        return self.target(target_id)

    def delete_target(self, target_id: int) -> None:
        self.x('DELETE FROM targets WHERE id = ?', [target_id])

    def set_status(self, target_id: int, status: str) -> dict:
        """Move a target on the board. Scheduled/Published need the facts that make them true."""
        t = self.target(target_id)
        if status not in STATUSES:
            raise ReelError(f'unknown status {status} (one of {", ".join(STATUSES)})')
        if status == 'Scheduled' and not (t['scheduled_at'] or t['external_id']):
            raise ReelError('Scheduled needs a scheduled upload: publish with a schedule first')
        if status in ('Published', 'Reviewed') and not (t['url'] or t['external_id']):
            raise ReelError(f'{status} needs the published URL: use "mark as published" (Instagram) or publish (YouTube)')
        self._update('targets', 'id', target_id, {'status': status}, {'status'})
        return self.target(target_id)

    def mark_published(self, target_id: int, url: str, published_at: float | None = None, external_id: str = '') -> dict:
        if not (url or external_id):
            raise ReelError('mark as published needs the post URL')
        if url and not re.match(r'https?://', url):
            raise ReelError('the URL must start with https://')
        t = self.target(target_id)
        when = published_at or now()
        self._update('targets', 'id', target_id, {'url': url, 'external_id': external_id or t['external_id'],
                                                  'published_at': when, 'status': 'Published'},
                     {'url', 'external_id', 'published_at', 'status'})
        self.add_post_publish_tasks(target_id, when)
        return self.target(target_id)

    def add_post_publish_tasks(self, target_id: int, when: float) -> None:
        t = self.target(target_id)
        for hours, title in POST_PUBLISH:
            self.add_task(title, when + hours * 3600, item_id=t['item_id'], target_id=target_id, kind='post-publish',
                          key=f'post:{target_id}:{hours}')

    # --- packages ---
    PACKAGE_FIELDS = {'titles', 'title', 'description', 'chapters', 'tags', 'pinned_comment'}

    def package(self, target_id: int) -> dict:
        p = self.one('SELECT * FROM packages WHERE target_id = ?', [target_id])
        if not p:
            self.target(target_id)
            self.x('INSERT INTO packages (target_id, updated_at) VALUES (?, ?)', [target_id, now()])
            p = self.one('SELECT * FROM packages WHERE target_id = ?', [target_id])
        return p

    def save_package(self, target_id: int, **fields) -> dict:
        self.package(target_id)
        if isinstance(fields.get('tags'), str):
            fields['tags'] = [t.strip() for t in fields['tags'].split(',') if t.strip()]
        self._update('packages', 'target_id', target_id, fields, self.PACKAGE_FIELDS)
        return self.package(target_id)

    # --- thumbnails ---
    def add_thumbnail(self, item_id: int, path, *, at: float, text: str, stamp: str = '', width: int = 0, height: int = 0,
                      size: int = 0) -> int:
        return self.x('INSERT INTO thumbnails (item_id, path, at, text, stamp, width, height, bytes, created_at) '
                      'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', [item_id, str(path), at, text, stamp, width, height, size, now()])

    def thumbnails(self, item_id: int) -> list[dict]:
        return self.q('SELECT * FROM thumbnails WHERE item_id = ? ORDER BY id DESC', [item_id])

    def thumbnail(self, thumb_id: int) -> dict:
        t = self.one('SELECT * FROM thumbnails WHERE id = ?', [thumb_id])
        if not t:
            raise ReelError(f'no thumbnail {thumb_id}')
        return t

    def chosen_thumbnail(self, item_id: int) -> dict | None:
        return self.one('SELECT * FROM thumbnails WHERE item_id = ? AND chosen = 1', [item_id])

    def choose_thumbnail(self, thumb_id: int) -> dict:
        t = self.thumbnail(thumb_id)
        with self.lock:
            self.x('UPDATE thumbnails SET chosen = 0 WHERE item_id = ?', [t['item_id']])
            self.x('UPDATE thumbnails SET chosen = 1 WHERE id = ?', [thumb_id])
        return self.thumbnail(thumb_id)

    # --- metrics ---
    def add_metrics(self, target_id: int, data: dict, source: str = 'manual') -> int:
        self.target(target_id)
        clean = {k: v for k, v in data.items() if v not in (None, '')}
        return self.x('INSERT INTO metrics (target_id, source, data, captured_at) VALUES (?, ?, ?, ?)',
                      [target_id, source, clean, now()])

    def latest_metrics(self, target_id: int) -> dict | None:
        return self.one('SELECT * FROM metrics WHERE target_id = ? ORDER BY captured_at DESC, id DESC LIMIT 1', [target_id])

    # --- tasks ---
    def add_task(self, title: str, due_at: float | None = None, *, item_id=None, target_id=None, kind: str = '',
                 key: str | None = None) -> int | None:
        """Insert a task; with a `key` the same reminder is only ever created once."""
        with self.lock:
            cur = self.conn.execute('INSERT OR IGNORE INTO tasks (key, kind, title, item_id, target_id, due_at, created_at) '
                                    'VALUES (?, ?, ?, ?, ?, ?, ?)', [key, kind, title, item_id, target_id, due_at or now(), now()])
            return cur.lastrowid if cur.rowcount else None

    def tasks(self, open_only: bool = True, item_id: int | None = None) -> list[dict]:
        sql, args = 'SELECT * FROM tasks WHERE 1=1', []
        if open_only:
            sql += ' AND done = 0'
        if item_id is not None:
            sql += ' AND item_id = ?'
            args.append(item_id)
        return self.q(sql + ' ORDER BY due_at', args)

    def finish_task(self, task_id: int, done: bool = True) -> None:
        self.x('UPDATE tasks SET done = ? WHERE id = ?', [int(done), task_id])

    # --- jobs ---
    def add_job(self, kind: str, *, prompt: str = '', command=None, item_id=None, target_id=None, status: str = 'queued') -> int:
        return self.x('INSERT INTO jobs (kind, item_id, target_id, prompt, command, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
                      [kind, item_id, target_id, prompt, command or [], status, now()])

    def job(self, job_id: int) -> dict:
        j = self.one('SELECT * FROM jobs WHERE id = ?', [job_id])
        if not j:
            raise ReelError(f'no job {job_id}')
        return j

    def jobs(self, *, item_id=None, kind=None, limit: int = 50) -> list[dict]:
        sql, args = 'SELECT * FROM jobs WHERE 1=1', []
        for col, v in (('item_id', item_id), ('kind', kind)):
            if v is not None:
                sql += f' AND {col} = ?'
                args.append(v)
        return self.q(sql + ' ORDER BY id DESC LIMIT ?', [*args, limit])

    def update_job(self, job_id: int, **fields) -> None:
        self._update('jobs', 'id', job_id, fields, {'status', 'draft', 'result', 'started_at', 'finished_at', 'log'}, stamp=False)

    def log(self, job_id: int, text: str) -> None:
        with self.lock:
            self.conn.execute("UPDATE jobs SET log = substr(coalesce(log, '') || ?, -?) WHERE id = ?", [text, MAX_LOG, job_id])

    # --- settings + internal state ---
    def settings(self) -> dict:
        stored = {r['key']: r['value'] for r in self.q("SELECT * FROM settings WHERE substr(key, 1, 1) != '_'")}
        out = {}
        for k, default in DEFAULT_SETTINGS.items():
            v = stored.get(k, default)
            out[k] = {**default, **v} if isinstance(default, dict) and isinstance(v, dict) else v
        return out

    def save_settings(self, changes: dict) -> dict:
        self._check_fields(changes, set(DEFAULT_SETTINGS))
        for key in ('agent_command', 'edit_agent_command'):
            cmd = changes.get(key)
            if cmd is not None and (not isinstance(cmd, list) or not cmd or not all(isinstance(c, str) for c in cmd)
                                    or not any('{prompt}' in c for c in cmd)):
                raise ReelError(f'{key} must be a list of strings with a "{{prompt}}" placeholder')
        if 'comment_replies' in changes and changes['comment_replies'] not in ('draft', 'auto_simple'):
            raise ReelError('comment_replies is draft or auto_simple')
        for k, v in changes.items():
            self.x('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', [k, json.dumps(v)])
        return self.settings()

    def autopilot(self) -> bool:
        return bool(self.settings()['autopilot'])

    def state(self, key: str, default=None):
        r = self.one('SELECT value FROM settings WHERE key = ?', ['_' + key])
        return default if r is None else r['value']

    def set_state(self, key: str, value) -> None:
        self.x('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', ['_' + key, json.dumps(value)])

    # --- YouTube cache ---
    def upsert_video(self, video_id: str, data: dict) -> dict:
        old = self.video(video_id) or {}
        merged = {**old, **data}
        self.x('INSERT OR REPLACE INTO videos (video_id, data, updated_at) VALUES (?, ?, ?)', [video_id, merged, now()])
        return merged

    def video(self, video_id: str) -> dict | None:
        r = self.one('SELECT data FROM videos WHERE video_id = ?', [video_id])
        return r['data'] if r else None

    def videos(self) -> list[dict]:
        return [{'id': r['video_id'], **(r['data'] or {})} for r in self.q('SELECT * FROM videos')]

    # --- YouTube quota (resets at midnight Pacific time; approximated as UTC-8) ---
    @staticmethod
    def quota_day(t: float | None = None) -> str:
        return time.strftime('%Y-%m-%d', time.gmtime((t or now()) - 8 * 3600))

    def add_quota(self, units: int) -> None:
        self.x('INSERT INTO quota (day, units) VALUES (?, ?) ON CONFLICT(day) DO UPDATE SET units = units + excluded.units',
               [self.quota_day(), units])

    def quota_used(self) -> int:
        r = self.one('SELECT units FROM quota WHERE day = ?', [self.quota_day()])
        return r['units'] if r else 0

    # --- Instagram reels made from dropped raw videos (reels.py runs them) ---
    REEL_FIELDS = {'raw', 'account', 'reference', 'idea', 'status', 'step', 'action', 'request', 'name', 'output',
                   'item_id', 'sample', 'rounds', 'error', 'posted_url', 'posted_at'}

    def add_reel(self, project: str, raw: str = '') -> int:
        t = now()
        return self.x('INSERT INTO reels (project, raw, created_at, updated_at) VALUES (?, ?, ?, ?)', [project, raw, t, t])

    def reel(self, reel_id: int) -> dict:
        r = self.one('SELECT * FROM reels WHERE id = ?', [reel_id])
        if not r:
            raise ReelError(f'no reel {reel_id}')
        return r

    def reels(self) -> list[dict]:
        return self.q('SELECT * FROM reels ORDER BY id DESC')

    def update_reel(self, reel_id: int, **fields) -> dict:
        self._update('reels', 'id', reel_id, fields, self.REEL_FIELDS)
        return self.reel(reel_id)

    def reel_log(self, reel_id: int, text: str) -> None:
        with self.lock:
            self.conn.execute("UPDATE reels SET log = substr(coalesce(log, '') || ?, -?) WHERE id = ?", [text, MAX_LOG, reel_id])

    def delete_reel(self, reel_id: int) -> None:
        self.x('DELETE FROM reels WHERE id = ?', [reel_id])

    # --- YouTube comments waiting for a reply (comments.py) ---
    COMMENT_FIELDS = {'status', 'draft', 'rule', 'agent_simple', 'reply_id', 'auto', 'note', 'posted_at', 'video_title'}

    def upsert_comment(self, c: dict) -> None:
        """New comments are inserted; known ones keep their draft and status."""
        self.x('INSERT OR IGNORE INTO comments (id, video_id, video_title, author, text, published_at, updated_at) '
               'VALUES (?, ?, ?, ?, ?, ?, ?)', [c['id'], c.get('video_id', ''), c.get('video_title', ''), c.get('author', ''),
                                                c.get('text', ''), c.get('published_at', ''), now()])

    def comment(self, comment_id: str) -> dict:
        c = self.one('SELECT * FROM comments WHERE id = ?', [comment_id])
        if not c:
            raise ReelError(f'no comment {comment_id}')
        return c

    def comments(self, statuses=None, limit: int = 200) -> list[dict]:
        if statuses:
            marks = ', '.join('?' * len(statuses))
            return self.q(f'SELECT * FROM comments WHERE status IN ({marks}) ORDER BY published_at DESC LIMIT ?',
                          [*statuses, limit])
        return self.q('SELECT * FROM comments ORDER BY published_at DESC LIMIT ?', [limit])

    def update_comment(self, comment_id: str, **fields) -> dict:
        self._update('comments', 'id', comment_id, fields, self.COMMENT_FIELDS)
        return self.comment(comment_id)


# --- import existing projects ----------------------------------------------------------------------------------------

def humanize(name: str) -> str:
    """interview_replay_01 -> Interview Replay #01."""
    words = name.replace('-', '_').split('_')
    return ' '.join(f'#{w}' if w.isdigit() else w.capitalize() for w in words if w)


def _project_status(p: Path, output: Path | None) -> str:
    if output and output.exists():
        return 'Rendered'
    if (p / 'storyboard.jpg').exists():
        return 'Storyboard'
    return 'Editing'


def import_projects(db: DB, work: Path = WORK, output_dir: Path = OUTPUT) -> list[int]:
    """work/*/plan.json -> items (once per project). Outputs that are not rendered yet are kept as the expected path."""
    have = {it['project'] for it in db.items()}
    accounts = db.settings()['instagram_accounts']
    created = []
    for plan_path in sorted(Path(work).glob('*/plan.json')):
        p = plan_path.parent
        proj = f'work/{p.name}'
        if p.name.startswith('eval_') or (p / 'eval.json').exists() or proj in have:
            continue
        try:
            plan = load_json(plan_path)
        except ValueError:
            continue
        meta = plan.get('meta') or {}
        wide = (plan.get('width') or 1080) > (plan.get('height') or 1920)
        out = Path(output_dir) / f'{p.name.replace("_", "-")}.mp4'
        out_rel = f'output/{out.name}'
        status = _project_status(p, out)
        blueprint = ''
        m = re.search(r'[Bb]lueprint:\s*(\S+\.md)', str(meta.get('notes') or ''))
        if m:
            blueprint = m.group(1)
        elif (p / 'blueprint.md').exists():
            blueprint = f'{proj}/blueprint.md'
        handle = meta.get('handle') or ''
        if wide:
            targets = [{'platform': 'youtube_long', 'status': status, 'file': out_rel}]
        else:
            ig = handle if handle in accounts else (accounts[0] if accounts else '')
            targets = [{'platform': 'instagram_reel', 'account': ig, 'status': status, 'file': out_rel},
                       {'platform': 'youtube_short', 'status': status, 'file': out_rel}]
        src = (plan.get('source') or {}).get('video', '') if isinstance(plan.get('source'), dict) else ''
        iid = db.add_item(humanize(p.name), idea=meta.get('title', ''), project=proj, source=src, outputs=[out_rel],
                          blueprint=blueprint, targets=targets)
        if meta.get('title'):
            for t in db.item(iid)['targets']:
                if t['platform'] != 'instagram_reel':
                    db.save_package(t['id'], titles=[{'text': meta['title'], 'score': None}], title=meta['title'])
        created.append(iid)
    return created
