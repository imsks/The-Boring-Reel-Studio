"""The dashboard server: stdlib ThreadingHTTPServer on 127.0.0.1 only.

  /                  the single-page UI (static/index.html, app.js, style.css; no build step)
  /api/*             JSON API (the UI, scripts and agents use it; see docs/TECHNICAL.md)
  /media?path=...    video/image previews, only files inside output/ and work/ (no traversal, Range support)
  /oauth/callback    Google's loopback redirect (state + PKCE)

Safety: the Host header must be 127.0.0.1/localhost (DNS rebinding), every state-changing request needs the header
`X-Reel: 1` and a same-origin Origin (CSRF), OAuth codes/tokens are never logged.
"""
from __future__ import annotations

import json
import mimetypes
import re
import secrets
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..studio import OUTPUT, ROOT, WORK, ReelError
from . import agent as agents
from . import checks, scheduler, thumbnails, youtube
from .db import CHECKLIST, DB, PLATFORMS, STATUSES, import_projects

DEFAULT_PORT = 4750
STATIC = Path(__file__).parent / 'static'
STATIC_FILES = {'/': 'index.html', '/index.html': 'index.html', '/static/app.js': 'app.js', '/static/style.css': 'style.css'}
MEDIA_EXT = {'.mp4', '.mov', '.m4v', '.webm', '.jpg', '.jpeg', '.png', '.webp', '.gif', '.vtt', '.srt'}
MAX_BODY = 5 * 1024 * 1024
CSP = ("default-src 'self'; img-src 'self' data:; media-src 'self'; style-src 'self'; script-src 'self'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def safe_media_path(path: str, roots=None) -> Path | None:
    """A file under output/ or work/ (after resolving symlinks and ..), with a media extension; else None."""
    if not path or '\x00' in path:
        return None
    try:
        p = (ROOT / path).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if p.suffix.lower() not in MEDIA_EXT or not p.is_file():
        return None
    for r in roots or (OUTPUT, WORK):
        try:
            p.relative_to(Path(r).resolve())
            return p
        except ValueError:
            continue
    return None


def media_url(path: str) -> str:
    return '/media?' + urllib.parse.urlencode({'path': path})


def read_text_in_root(path: str, exts=('.md', '.txt')) -> str | None:
    if not path:
        return None
    p = (ROOT / path).resolve()
    try:
        p.relative_to(ROOT)
    except ValueError:
        return None
    return p.read_text(errors='replace')[:200_000] if p.suffix in exts and p.is_file() else None


class App:
    def __init__(self, db: DB, *, agent: agents.AgentRunner | None = None, transport=None, port: int = DEFAULT_PORT):
        self.db, self.port, self.transport = db, port, transport
        self.agent = agent or agents.AgentRunner(db)
        self.oauth_pending: dict[str, tuple[str, str, float]] = {}
        for j in db.q("SELECT id FROM jobs WHERE status IN ('queued', 'running')"):
            db.log(j['id'], 'interrupted: the dashboard restarted\n')
            db.update_job(j['id'], status='failed')

    @property
    def origins(self) -> set[str]:
        return {f'http://127.0.0.1:{self.port}', f'http://localhost:{self.port}'}

    def youtube(self) -> youtube.YouTube:
        return youtube.YouTube(self.transport, token=youtube.OAuth(self.transport).access_token, on_quota=self.db.add_quota)

    # --- views ---
    def item_view(self, item_id: int) -> dict:
        db = self.db
        it = db.item(item_id)
        for t in it['targets']:
            t['package'] = db.package(t['id'])
            cs = checks.target_checks(db, t['id'])
            t['checks'] = [c.as_dict() for c in cs]
            t['blocked'] = len(checks.blocking(cs))
            t['metrics'] = db.latest_metrics(t['id'])
            t['video'] = db.video(t['external_id']) if t['external_id'] else None
            t['file_exists'] = bool(t['file'] and safe_media_path(t['file']))
            t['file_url'] = media_url(t['file']) if t['file_exists'] else None
        files = []
        for f in dict.fromkeys([*(it['outputs'] or []), *(t['file'] for t in it['targets'] if t['file'])]):
            ok = safe_media_path(f) is not None
            files.append({'path': f, 'exists': ok, 'url': media_url(f) if ok else None})
        it['files'] = files
        it['thumbnails'] = [{**th, 'url': f'/api/thumbnails/{th["id"]}/image', 'exists': Path(th['path']).is_file()}
                            for th in db.thumbnails(item_id)]
        it['jobs'] = [self.job_view(j, full=False) for j in db.jobs(item_id=item_id, limit=20)]
        it['tasks'] = db.tasks(item_id=item_id)
        it['blueprint_text'] = read_text_in_root(it['blueprint'])
        sb = f'{it["project"]}/storyboard.jpg' if it.get('project') else ''
        it['storyboard_url'] = media_url(sb) if sb and safe_media_path(sb) else None
        it['checklist_labels'] = CHECKLIST
        return it

    @staticmethod
    def job_view(j: dict, full: bool = True) -> dict:
        m = re.search(r'^Topic: (.+)$', j.get('prompt') or '', flags=re.M)
        out = {**j, 'topic': m.group(1) if m else None}
        if not full:
            out['log'] = (j.get('log') or '')[-2000:]
            out.pop('prompt', None)
        return out

    def state(self) -> dict:
        db = self.db
        return {'statuses': STATUSES, 'platforms': PLATFORMS, 'checklist': CHECKLIST,
                'youtube': self.youtube_state(), 'tasks_open': len(db.tasks()),
                'jobs_running': len(db.q("SELECT id FROM jobs WHERE status IN ('queued', 'running')"))}

    def youtube_state(self) -> dict:
        db = self.db
        return {'client': youtube.load_client() is not None, 'connected': youtube.connected(),
                'channel': db.state('youtube_channel'), 'last_sync': db.state('last_sync'),
                'quota_used': db.quota_used(), 'quota_left': youtube.quota_left(db), 'quota_daily': youtube.DAILY_QUOTA,
                'costs': youtube.COST, 'redirect_uri': f'http://127.0.0.1:{self.port}/oauth/callback',
                'scopes': youtube.SCOPES}

    def analytics(self) -> dict:
        db = self.db
        linked = {t['external_id']: t['item_id'] for t in db.q("SELECT external_id, item_id FROM targets WHERE external_id != ''")}
        vids = sorted(db.videos(), key=lambda v: v.get('published') or '', reverse=True)
        for v in vids:
            v['item_id'] = linked.get(v['id'])
        ig = []
        for t in db.q("SELECT t.*, i.title FROM targets t JOIN items i ON i.id = t.item_id "
                      "WHERE t.platform = 'instagram_reel' ORDER BY t.published_at DESC"):
            m = db.latest_metrics(t['id'])
            ig.append({**t, 'metrics': (m or {}).get('data') or {}, 'captured_at': (m or {}).get('captured_at')})
        return {'youtube': self.youtube_state(), 'videos': vids, 'instagram': ig}

    def mentor(self) -> dict:
        db = self.db
        reports = [j for j in db.jobs(kind='weekly_review', limit=10) if j['status'] not in ('rejected', 'failed')]
        return {'report': reports[0] if reports else None, 'cadence': scheduler.cadence(db), 'tasks': db.tasks(),
                'history': [{k: j[k] for k in ('id', 'status', 'created_at')} for j in db.jobs(kind='weekly_review', limit=10)]}

    # --- actions ---
    def start_thumbnail(self, item_id: int, body: dict) -> dict:
        db = self.db
        cfg = db.settings()['thumbnail']
        at = float(body.get('at', cfg.get('at', 5)))
        text, stamp, side = body.get('text', ''), body.get('stamp'), body.get('side')
        thumbnails.build_props(None, text, stamp=stamp or '', side=side or cfg.get('side') or 'left')  # validate now
        thumbnails.source_video(db.item(item_id))
        job = agents.run_job(db, 'thumbnail', lambda log: thumbnails.make_thumbnail(db, item_id, at=at, text=text, stamp=stamp,
                                                                                    side=side), item_id=item_id)
        return {'job': job}

    def start_agent(self, item_id: int, body: dict) -> dict:
        db = self.db
        kind = body.get('kind')
        it = db.item(item_id)
        if kind == 'package':
            tid = int(body.get('target_id') or it['targets'][0]['id'])
            t = db.target(tid)
            prompt = agents.package_prompt(it, t, db.package(tid))
            return {'job': self.agent.submit('package', prompt, item_id=item_id, target_id=tid)}
        if kind == 'research':
            return self.start_research({'topic': body.get('topic') or it['title'], 'item_id': item_id,
                                        'youtube': body.get('youtube', True)})
        raise ReelError('kind is package or research')

    def start_research(self, body: dict) -> dict:
        topic = (body.get('topic') or '').strip()
        if not topic:
            raise ReelError('a research topic is needed')
        item_id = body.get('item_id')
        if body.get('youtube') and youtube.connected():
            def work(log):
                outs = self.youtube().outliers(topic)
                log(f'{len(outs)} videos; top outlier {outs[0]["outlier"] if outs else "-"}x')
                job = self.agent.submit('research', agents.research_prompt(topic, outs), item_id=item_id)
                return {'topic': topic, 'outliers': outs, 'agent_job': job}

            return {'job': agents.run_job(self.db, 'youtube_research', work, item_id=item_id)}
        return {'job': self.agent.submit('research', agents.research_prompt(topic), item_id=item_id)}

    def start_publish(self, target_id: int, body: dict) -> dict:
        db = self.db
        if body.get('confirm') is not True:
            raise ReelError('publishing needs the explicit confirmation')
        if not youtube.connected():
            raise ReelError('YouTube is not connected (Settings -> YouTube)')
        failed = checks.blocking(checks.target_checks(db, target_id))
        if failed:
            raise ReelError('blocked by the pre-publish checks: ' + '; '.join(c.label for c in failed))
        if body.get('schedule'):
            youtube.schedule_time(body['schedule'])
        t = db.target(target_id)
        job = agents.run_job(db, 'youtube_upload', lambda log: youtube.publish(
            db, self.youtube(), target_id, confirm=True, schedule=body.get('schedule') or None,
            privacy=body.get('privacy') or None, log=log), item_id=t['item_id'], target_id=target_id)
        return {'job': job}

    def youtube_connect(self) -> dict:
        client = youtube.load_client()
        if not client:
            raise ReelError('paste the Desktop OAuth client JSON first (Settings -> YouTube, step 6)')
        verifier, challenge = youtube.pkce()
        state = secrets.token_urlsafe(24)
        redirect = f'http://127.0.0.1:{self.port}/oauth/callback'
        now = time.time()
        self.oauth_pending = {k: v for k, v in self.oauth_pending.items() if now - v[2] < 600}
        self.oauth_pending[state] = (verifier, redirect, now)
        return {'url': youtube.auth_url(client, redirect, state, challenge)}

    def oauth_callback(self, query: dict) -> str:
        state = (query.get('state') or [''])[0]
        pending = self.oauth_pending.pop(state, None)
        if not pending or time.time() - pending[2] > 600:
            raise ReelError('this sign-in link expired or was not started here - press Connect again')
        if query.get('error'):
            raise ReelError(f'Google said: {query["error"][0]}')
        code = (query.get('code') or [''])[0]
        if not code:
            raise ReelError('no authorization code')
        youtube.OAuth(self.transport).exchange(code, pending[0], pending[1])
        return 'connected'


# --- routes: (method, pattern, fn(app, match, body, query)) -----------------------------------------------------------

def _int(m, i=1) -> int:
    return int(m.group(i))


def _metrics_body(body: dict) -> dict:
    keys = ('views', 'likes', 'comments', 'saves', 'shares', 'follows', 'reach')
    out = {}
    for k in keys:
        v = body.get(k)
        if v not in (None, ''):
            try:
                out[k] = int(v)
            except (TypeError, ValueError) as e:
                raise ReelError(f'{k} must be a whole number') from e
    if not out:
        raise ReelError('type at least one number')
    return out


def _published(app: App, tid: int, body: dict) -> dict:
    when = None
    if body.get('date'):
        try:
            when = time.mktime(time.strptime(body['date'][:10], '%Y-%m-%d'))
        except ValueError as e:
            raise ReelError('date is YYYY-MM-DD') from e
    if body.get('account'):
        app.db.update_target(tid, account=body['account'])
    return app.db.mark_published(tid, (body.get('url') or '').strip(), when)


def _approve(app: App, job_id: int, body: dict) -> dict:
    return agents.approve(app.db, job_id, body.get('draft'))


def _choose(app: App, thumb_id: int) -> dict:
    return app.db.choose_thumbnail(thumb_id)


def _new_item(app: App, body: dict) -> dict:
    targets = body.get('targets') or []
    iid = app.db.add_item(body.get('title', ''), idea=body.get('idea', ''), pillar=body.get('pillar', ''),
                          project=body.get('project', ''), targets=[t if isinstance(t, dict) else {'platform': t} for t in targets])
    return app.item_view(iid)


ROUTES = [
    ('GET', r'/api/state', lambda a, m, b, q: a.state()),
    ('GET', r'/api/items', lambda a, m, b, q: a.db.items()),
    ('POST', r'/api/items', lambda a, m, b, q: _new_item(a, b)),
    ('POST', r'/api/items/import', lambda a, m, b, q: {'created': import_projects(a.db)}),
    ('GET', r'/api/items/(\d+)', lambda a, m, b, q: a.item_view(_int(m))),
    ('PATCH', r'/api/items/(\d+)', lambda a, m, b, q: a.db.update_item(_int(m), **b) and a.item_view(_int(m))),
    ('DELETE', r'/api/items/(\d+)', lambda a, m, b, q: a.db.delete_item(_int(m)) or {'ok': True}),
    ('POST', r'/api/items/(\d+)/checklist', lambda a, m, b, q: a.db.set_check(_int(m), b.get('key', ''), bool(b.get('value')))
     and a.item_view(_int(m))),
    ('POST', r'/api/items/(\d+)/targets', lambda a, m, b, q: {'id': a.db.add_target(
        _int(m), b.get('platform', ''), account=b.get('account', ''), file=b.get('file', ''))}),
    ('POST', r'/api/items/(\d+)/thumbnails', lambda a, m, b, q: a.start_thumbnail(_int(m), b)),
    ('POST', r'/api/items/(\d+)/agent', lambda a, m, b, q: a.start_agent(_int(m), b)),
    ('PATCH', r'/api/targets/(\d+)', lambda a, m, b, q: a.db.update_target(_int(m), **b)),
    ('DELETE', r'/api/targets/(\d+)', lambda a, m, b, q: a.db.delete_target(_int(m)) or {'ok': True}),
    ('POST', r'/api/targets/(\d+)/move', lambda a, m, b, q: a.db.set_status(_int(m), b.get('status', ''))),
    ('PUT', r'/api/targets/(\d+)/package', lambda a, m, b, q: a.db.save_package(_int(m), **b)),
    ('GET', r'/api/targets/(\d+)/checks', lambda a, m, b, q: [c.as_dict() for c in checks.target_checks(a.db, _int(m))]),
    ('POST', r'/api/targets/(\d+)/publish', lambda a, m, b, q: a.start_publish(_int(m), b)),
    ('POST', r'/api/targets/(\d+)/published', lambda a, m, b, q: _published(a, _int(m), b)),
    ('POST', r'/api/targets/(\d+)/metrics', lambda a, m, b, q: {'id': a.db.add_metrics(_int(m), _metrics_body(b))}),
    ('POST', r'/api/thumbnails/(\d+)/choose', lambda a, m, b, q: _choose(a, _int(m))),
    ('GET', r'/api/jobs', lambda a, m, b, q: [a.job_view(j, full=False) for j in a.db.jobs(
        item_id=int(q['item_id'][0]) if q.get('item_id') else None, kind=(q.get('kind') or [None])[0])]),
    ('GET', r'/api/jobs/(\d+)', lambda a, m, b, q: a.job_view(a.db.job(_int(m)))),
    ('POST', r'/api/jobs/(\d+)/approve', lambda a, m, b, q: _approve(a, _int(m), b)),
    ('POST', r'/api/jobs/(\d+)/reject', lambda a, m, b, q: agents.reject(a.db, _int(m))),
    ('POST', r'/api/research', lambda a, m, b, q: a.start_research(b)),
    ('GET', r'/api/analytics', lambda a, m, b, q: a.analytics()),
    ('GET', r'/api/mentor', lambda a, m, b, q: a.mentor()),
    ('POST', r'/api/mentor/run', lambda a, m, b, q: {'job': a.agent.submit(
        'weekly_review', agents.weekly_prompt(scheduler.weekly_summary(a.db)))}),
    ('GET', r'/api/tasks', lambda a, m, b, q: a.db.tasks()),
    ('POST', r'/api/tasks/(\d+)/done', lambda a, m, b, q: a.db.finish_task(_int(m), b.get('done', True)) or {'ok': True}),
    ('GET', r'/api/settings', lambda a, m, b, q: a.db.settings()),
    ('PUT', r'/api/settings', lambda a, m, b, q: a.db.save_settings(b)),
    ('GET', r'/api/youtube', lambda a, m, b, q: a.youtube_state()),
    ('POST', r'/api/youtube/client', lambda a, m, b, q: youtube.save_client(b.get('json', '')) and a.youtube_state()),
    ('POST', r'/api/youtube/connect', lambda a, m, b, q: a.youtube_connect()),
    ('POST', r'/api/youtube/disconnect', lambda a, m, b, q: youtube.OAuth(a.transport).disconnect() or a.youtube_state()),
    ('POST', r'/api/youtube/sync', lambda a, m, b, q: {'job': agents.run_job(
        a.db, 'youtube_sync', lambda log: youtube.sync(a.db, a.youtube(), log=log))}),
]
ROUTES = [(meth, re.compile(f'^{pat}$'), fn) for meth, pat, fn in ROUTES]


class Handler(BaseHTTPRequestHandler):
    server_version = 'reelstudio'
    sys_version = ''
    protocol_version = 'HTTP/1.1'

    @property
    def app(self) -> App:
        return self.server.app  # type: ignore[attr-defined]

    def log_message(self, fmt, *args):  # never log query strings (the OAuth code travels in one)
        if args and str(args[1] if len(args) > 1 else '').startswith(('4', '5')):
            sys.stderr.write(f'{self.command} {urllib.parse.urlsplit(self.path).path} -> {args[1]}\n')

    # --- responses ---
    def _headers(self, status: int, ctype: str, length: int, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(length))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', CSP)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if self.close_connection:
            self.send_header('Connection', 'close')
        self.end_headers()

    def send_json(self, status: int, data) -> None:
        body = json.dumps(data, ensure_ascii=False, default=str).encode()
        if status >= 400:
            self.close_connection = True  # an unread request body must not leak into the next keep-alive request
        self._headers(status, 'application/json; charset=utf-8', len(body), {'Cache-Control': 'no-store'})
        if self.command != 'HEAD':
            self.wfile.write(body)

    def send_text(self, status: int, text: str, ctype: str = 'text/plain; charset=utf-8', extra=None) -> None:
        body = text.encode()
        self._headers(status, ctype, len(body), extra)
        if self.command != 'HEAD':
            self.wfile.write(body)

    # --- guards ---
    def host_ok(self) -> bool:
        return (self.headers.get('Host') or '') in {o.split('//', 1)[1] for o in self.app.origins}

    def csrf_ok(self) -> bool:
        if self.headers.get('X-Reel') != '1':
            return False
        origin = self.headers.get('Origin')
        if origin and origin not in self.app.origins:
            return False
        return self.headers.get('Sec-Fetch-Site') in (None, 'same-origin', 'none')

    # --- dispatch ---
    def do_GET(self):
        self.dispatch('GET')

    def do_HEAD(self):
        self.dispatch('GET')

    def do_POST(self):
        self.dispatch('POST')

    def do_PUT(self):
        self.dispatch('PUT')

    def do_PATCH(self):
        self.dispatch('PATCH')

    def do_DELETE(self):
        self.dispatch('DELETE')

    def dispatch(self, method: str) -> None:
        url = urllib.parse.urlsplit(self.path)
        path, query = url.path, urllib.parse.parse_qs(url.query)
        if not self.host_ok():
            return self.send_json(403, {'error': 'bad Host header (open http://127.0.0.1:<port>)'})
        if method != 'GET' and not self.csrf_ok():
            return self.send_json(403, {'error': 'missing X-Reel header or cross-origin request'})
        try:
            if path.startswith('/api/'):
                return self.api(method, path, query)
            if method != 'GET':
                return self.send_json(405, {'error': 'method not allowed'})
            if path == '/media':
                return self.media((query.get('path') or [''])[0])
            if path == '/oauth/callback':
                return self.oauth(query)
            if path in STATIC_FILES:
                f = STATIC / STATIC_FILES[path]
                ctype = mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
                return self.send_text(200, f.read_text(), f'{ctype}; charset=utf-8', {'Cache-Control': 'no-cache'})
            return self.send_json(404, {'error': 'not found'})
        except (BrokenPipeError, ConnectionResetError):
            return None

    def api(self, method: str, path: str, query: dict) -> None:
        m = re.match(r'^/api/thumbnails/(\d+)/image$', path)
        if method == 'GET' and m:
            try:
                th = self.app.db.thumbnail(int(m.group(1)))
            except ReelError:
                return self.send_json(404, {'error': 'no such thumbnail'})
            return self.send_file(Path(th['path']))
        body = {}
        if method in ('POST', 'PUT', 'PATCH'):
            n = int(self.headers.get('Content-Length') or 0)
            if n > MAX_BODY:
                return self.send_json(413, {'error': 'request too large'})
            raw = self.rfile.read(n) if n else b''
            try:
                body = json.loads(raw or b'{}')
            except ValueError:
                return self.send_json(400, {'error': 'the body must be JSON'})
            if not isinstance(body, dict):
                return self.send_json(400, {'error': 'the body must be a JSON object'})
        allowed = []
        for meth, rx, fn in ROUTES:
            mm = rx.match(path)
            if not mm:
                continue
            allowed.append(meth)
            if meth == method:
                try:
                    return self.send_json(200, fn(self.app, mm, body, query))
                except ReelError as e:
                    return self.send_json(400, {'error': str(e)})
                except (TypeError, ValueError, KeyError, IndexError) as e:
                    return self.send_json(400, {'error': f'bad request: {e}'})
                except Exception as e:  # noqa: BLE001 - report, keep serving
                    return self.send_json(500, {'error': f'{type(e).__name__}: {e}'})
        return self.send_json(405 if allowed else 404, {'error': 'method not allowed' if allowed else 'no such API route'})

    def media(self, rel_path: str) -> None:
        p = safe_media_path(rel_path)
        if not p:
            return self.send_json(404, {'error': 'not found (only files inside output/ and work/)'})
        return self.send_file(p)

    def send_file(self, p: Path) -> None:
        if not p.is_file():
            return self.send_json(404, {'error': 'file missing'})
        size = p.stat().st_size
        ctype = mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
        start, end, status = 0, size - 1, 200
        rng = re.match(r'bytes=(\d*)-(\d*)$', self.headers.get('Range') or '')
        if rng and size:
            a, b = rng.groups()
            if a:
                start, end = int(a), min(int(b) if b else size - 1, size - 1)
            elif b:
                start, end = max(size - int(b), 0), size - 1
            if start > end or start >= size:
                return self.send_text(416, '', extra={'Content-Range': f'bytes */{size}'})
            status = 206
        extra = {'Accept-Ranges': 'bytes', 'Cache-Control': 'no-cache'}
        if status == 206:
            extra['Content-Range'] = f'bytes {start}-{end}/{size}'
        self._headers(status, ctype, end - start + 1, extra)
        if self.command == 'HEAD':
            return None
        with open(p, 'rb') as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)
        return None

    def oauth(self, query: dict) -> None:
        try:
            self.app.oauth_callback(query)
        except ReelError as e:
            msg = str(e).replace('<', '&lt;')
            return self.send_text(400, f'<!doctype html><meta charset="utf-8"><p>YouTube not connected: {msg}</p>'
                                  '<p><a href="/#/settings">Back to the dashboard</a></p>', 'text/html; charset=utf-8')
        return self.send_text(302, '', extra={'Location': '/#/settings'})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, app: App, port: int):
        super().__init__(('127.0.0.1', port), Handler)
        self.app = app
        app.port = self.server_address[1]


def make_server(db: DB | None = None, port: int = DEFAULT_PORT, **kw) -> Server:
    db = db or DB()
    try:
        return Server(App(db, port=port, **kw), port)
    except OSError as e:
        raise ReelError(f'port {port} is busy ({e.strerror}) - is the dashboard already running? Try --port') from e


def serve(port: int = DEFAULT_PORT, *, open_browser: bool = True, run_scheduler: bool = True) -> None:
    httpd = make_server(port=port)
    app = httpd.app
    sched = scheduler.Scheduler(app.db, app.agent)
    if run_scheduler:
        sched.start()
    url = f'http://127.0.0.1:{app.port}/'
    print(f'Growth Studio dashboard: {url}  (data: {app.db.path}; Ctrl+C stops it)', flush=True)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        sched.stop()
        httpd.server_close()
