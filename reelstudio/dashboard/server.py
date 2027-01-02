"""The dashboard server: stdlib ThreadingHTTPServer on 127.0.0.1 only.

  /                  the UI (static/index.html, app.js, style.css; no build step): YouTube | Instagram | Autopilot
  /api/*             JSON API (see docs/TECHNICAL.md §16)
  /media?path=...    previews/downloads, only files inside output/ and work/ (no traversal, Range support)
  /oauth/callback    Google's loopback redirect (state + PKCE)

Safety: the Host header must be 127.0.0.1/localhost (DNS rebinding), every state-changing request needs the header
`X-Reel: 1` and a same-origin Origin (CSRF), OAuth codes/tokens are never logged.
"""
from __future__ import annotations

import json
import mimetypes
import re
import secrets
import shlex
import shutil
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import studio
from ..studio import OUTPUT, ROOT, WORK, ReelError
from . import agent as agents
from . import checks, comments, profile, reels, scheduler, thumbnails, youtube
from .db import CHECKLIST, DB, PLATFORMS, home

DEFAULT_PORT = 4750
STATIC = Path(__file__).parent / 'static'
STATIC_FILES = {'/': 'index.html', '/index.html': 'index.html', '/static/app.js': 'app.js', '/static/style.css': 'style.css'}
MEDIA_EXT = {'.mp4', '.mov', '.m4v', '.webm', '.jpg', '.jpeg', '.png', '.webp', '.gif', '.vtt', '.srt'}
MAX_BODY = 5 * 1024 * 1024
MAX_THUMB = 2 * 1024 * 1024
VIDEO_ID = re.compile(r'^[\w-]{6,20}$')
IDEA_PILLAR = 'from Ideas'
CSP = ("default-src 'self'; img-src 'self' data: https://i.ytimg.com; media-src 'self'; style-src 'self'; "
       "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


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


class App:
    def __init__(self, db: DB, *, agent: agents.AgentRunner | None = None, worker: reels.ReelWorker | None = None,
                 transport=None, port: int = DEFAULT_PORT):
        self.db, self.port, self.transport = db, port, transport
        self.agent = agent or agents.AgentRunner(db)
        self.agent.handlers.update({'comment_replies': self._on_replies, 'ideas': lambda job: None,
                                    'weekly_review': lambda job: None})
        self.worker = worker or reels.ReelWorker(db, agent=self.agent)
        self.oauth_pending: dict[str, tuple[str, str, float]] = {}
        for j in db.q("SELECT id FROM jobs WHERE status IN ('queued', 'running')"):
            db.log(j['id'], 'interrupted: the dashboard restarted\n')
            db.update_job(j['id'], status='failed')
        self.worker.resume_after_restart()

    @property
    def origins(self) -> set[str]:
        return {f'http://127.0.0.1:{self.port}', f'http://localhost:{self.port}'}

    @staticmethod
    def require_youtube() -> None:
        if not youtube.connected():
            raise ReelError('Connect YouTube first: Settings → YouTube')

    def youtube(self) -> youtube.YouTube:
        self.require_youtube()
        return youtube.YouTube(self.transport, token=youtube.OAuth(self.transport).access_token, on_quota=self.db.add_quota)

    # --- what autopilot (scheduler.Actions) and the buttons start ---
    def sync(self) -> dict:
        self.require_youtube()

        def work(log):
            res = youtube.sync(self.db, self.youtube(), log=log)
            if res.get('new_comments') and self.db.autopilot():
                self.draft_replies()
            return res

        return {'job': agents.run_job(self.db, 'youtube_sync', work)}

    def draft_replies(self, ids: list[str] | None = None) -> dict:
        self.require_youtube()
        todo = [self.db.comment(i) for i in ids] if ids else self.db.comments(['new'], limit=30)
        todo = [c for c in todo if c['status'] in ('new', 'draft')]
        if not todo:
            raise ReelError('no comments waiting for a reply')
        if self.agent.busy('comment_replies'):
            raise ReelError('replies are already being drafted')
        channel = (self.db.state('youtube_channel') or {}).get('title', '')
        return {'job': self.agent.submit('comment_replies', agents.replies_prompt(todo, channel))}

    def _on_replies(self, job: dict) -> None:
        post = (lambda cid, text: self.youtube().reply(cid, text)) if youtube.connected() else None
        comments.apply_drafts(self.db, job, post)

    def weekly_review(self) -> dict:
        self.require_youtube()
        if self.agent.busy('weekly_review'):
            raise ReelError('the weekly review is already running')
        return {'job': self.agent.submit('weekly_review', agents.weekly_prompt(scheduler.weekly_summary(self.db)))}

    def refresh_ideas(self, topic: str = '') -> dict:
        if self.agent.busy('ideas'):
            raise ReelError('ideas are already being researched')
        topic = topic.strip() or next(iter(self.db.settings().get('idea_topics') or []), '')
        summary = scheduler.weekly_summary(self.db)
        if topic and youtube.connected():
            def work(log):
                outs = self.youtube().outliers(topic)
                log(f'{len(outs)} similar videos found')
                return {'agent_job': self.agent.submit('ideas', agents.ideas_prompt(summary, outs, topic))}

            return {'job': agents.run_job(self.db, 'ideas_research', work)}
        return {'job': self.agent.submit('ideas', agents.ideas_prompt(summary, None, topic))}

    def start_reel(self, reel_id: int, details: dict | None = None) -> dict:
        r = self.db.reel(reel_id)
        if r['status'] not in ('new', 'failed'):
            raise ReelError('this reel is already under way')
        if details is not None:
            ref = (details.get('reference') or '').strip()
            if ref and not re.match(r'https?://', ref):
                raise ReelError('the reference must be a link (https://...)')
            account = (details.get('account') or '').strip()
            if account and account not in self.db.settings()['instagram_accounts']:
                raise ReelError(f'unknown account {account} (Settings)')
            self.db.update_reel(reel_id, reference=ref, idea=(details.get('idea') or '').strip(), account=account)
        elif not r['account']:
            self.db.update_reel(reel_id, account=next(iter(self.db.settings()['instagram_accounts']), ''))
        return reels.view(self.db, self.worker.enqueue(reel_id, 'edit'), self.worker)

    # --- views ---
    def state(self) -> dict:
        s = self.db.settings()
        return {'autopilot': bool(s['autopilot']), 'accounts': s['instagram_accounts'], 'youtube': self.youtube_state(),
                'has_profile': studio.PROFILE_FILE.exists(), 'checklist': CHECKLIST, 'platforms': PLATFORMS}

    def youtube_state(self) -> dict:
        db = self.db
        return {'client': youtube.load_client() is not None, 'connected': youtube.connected(),
                'channel': db.state('youtube_channel'), 'last_sync': db.state('last_sync'),
                'quota_used': db.quota_used(), 'quota_left': youtube.quota_left(db), 'quota_daily': youtube.DAILY_QUOTA,
                'costs': youtube.COST, 'redirect_uri': f'http://127.0.0.1:{self.port}/oauth/callback',
                'scopes': youtube.SCOPES}

    def _latest(self, kind: str) -> dict | None:
        for j in self.db.jobs(kind=kind, limit=10):
            if j['status'] in ('draft', 'applied'):
                return j
        return None

    def _busy(self) -> list[str]:
        return [j['kind'] for j in self.db.q("SELECT kind FROM jobs WHERE status IN ('queued', 'running')")]

    def video_view(self, v: dict) -> dict:
        db = self.db
        vid = v['id']
        out = {k: v.get(k) for k in ('id', 'title', 'published', 'views', 'likes', 'comments', 'ctr', 'impressions',
                                     'privacy', 'duration')}
        out['thumb'] = f'https://i.ytimg.com/vi/{vid}/mqdefault.jpg'
        out['leave'] = youtube.leave_point(v)
        out['watch_hours'] = round(((v.get('analytics') or {}).get('estimatedMinutesWatched') or 0) / 60, 1)
        out['project'] = youtube.project_for(db, vid, v.get('title', ''))
        t = db.one("SELECT * FROM targets WHERE external_id = ?", [vid])
        out['item_id'] = t['item_id'] if t else None
        out['thumbnails'] = [{**th, 'url': f'/api/thumbnails/{th["id"]}/image'} for th in db.thumbnails(t['item_id'])] if t else []
        job_id = db.state(f'meta_job:{vid}')
        job = db.one('SELECT id, status, result FROM jobs WHERE id = ?', [job_id]) if job_id else None
        out['draft'] = job
        return out

    def youtube_overview(self) -> dict:
        db = self.db
        ideas = self._latest('ideas')
        ideas_view = {'ideas': {'list': (ideas['result'] or {}).get('ideas') or [] if ideas else [],
                                'at': ideas['finished_at'] if ideas else None},
                      'my_ideas': [it for it in db.items() if it['pillar'] == IDEA_PILLAR], 'busy': self._busy()}
        if not youtube.connected():  # Ideas work without the API; the rest needs the connection
            return {'youtube': self.youtube_state(), **ideas_view}
        review = self._latest('weekly_review')
        vids = sorted(db.videos(), key=lambda v: v.get('published') or '', reverse=True)
        uploads = []
        for t in db.q("SELECT t.*, i.title AS item_title, i.pillar FROM targets t JOIN items i ON i.id = t.item_id "
                      "WHERE t.platform LIKE 'youtube%' AND t.external_id = '' ORDER BY t.id DESC"):
            if t['pillar'] == IDEA_PILLAR and not t['file']:
                continue
            uploads.append({'target_id': t['id'], 'item_id': t['item_id'], 'title': db.package(t['id'])['title'] or t['item_title'],
                            'platform': t['platform'], 'file': t['file'], 'file_exists': bool(t['file'] and safe_media_path(t['file']))})
        used = {t['file'] for t in db.q("SELECT file FROM targets WHERE file != ''")}
        files = sorted((f'output/{p.name}' for p in OUTPUT.glob('*.mp4') if not p.stem.endswith('_nomusic')), reverse=True)
        return {
            'youtube': self.youtube_state(),
            'week': db.state('week'),
            'review': {'id': review['id'], 'at': review['finished_at'], 'actions': (review['result'] or {}).get('actions') or [],
                       'text': review['draft']} if review else None,
            'reminders': [t for t in db.tasks() if t['kind'] in ('reminder', 'post-publish') and t['due_at'] <= time.time()][:6],
            'videos': [self.video_view(v) for v in vids],
            'comments': {'waiting': db.comments(['new', 'draft']),
                         'auto': [c for c in db.comments(['posted']) if c['auto']][:20],
                         'replied': len(db.comments(['posted']))},
            'uploads': uploads,
            'files': [f for f in files if f not in used],
            **ideas_view,
        }

    def item_view(self, item_id: int) -> dict:
        db = self.db
        it = db.item(item_id)
        for t in it['targets']:
            t['package'] = db.package(t['id'])
            cs = checks.target_checks(db, t['id'])
            t['checks'] = [c.as_dict() for c in cs]
            t['blocked'] = len(checks.blocking(cs))
            t['file_url'] = media_url(t['file']) if t['file'] and safe_media_path(t['file']) else None
            drafts = [j for j in db.jobs(item_id=item_id, kind='package', limit=5) if j['target_id'] == t['id']]
            t['draft'] = drafts[0] if drafts else None
        it['thumbnails'] = [{**th, 'url': f'/api/thumbnails/{th["id"]}/image', 'exists': Path(th['path']).is_file()}
                            for th in db.thumbnails(item_id)]
        it['checklist_labels'] = CHECKLIST
        return it

    def instagram(self) -> dict:
        order = {'canvas': 0, 'failed': 1, 'queued': 2, 'working': 2, 'rendering': 2, 'ready': 3, 'new': 4, 'posted': 5}
        rows = sorted(self.db.reels(), key=lambda r: (order.get(r['status'], 9), -r['id']))
        return {'reels': [reels.view(self.db, r, self.worker) for r in rows],
                'accounts': self.db.settings()['instagram_accounts'], 'has_profile': studio.PROFILE_FILE.exists()}

    # --- YouTube actions ---
    def _video_id(self, vid: str) -> str:
        if not VIDEO_ID.match(vid or ''):
            raise ReelError('bad video id')
        return vid

    def generate_meta(self, vid: str) -> dict:
        self.require_youtube()
        vid = self._video_id(vid)
        v = self.db.video(vid) or {}
        words = ''
        proj = youtube.project_for(self.db, vid, v.get('title', ''))
        if proj and (ROOT / proj / 'words.txt').is_file():
            words = (ROOT / proj / 'words.txt').read_text(errors='replace')
        job = self.agent.submit('video_meta', agents.video_meta_prompt({**v, 'id': vid}, words))
        self.db.set_state(f'meta_job:{vid}', job)
        return {'job': job}

    def update_meta(self, vid: str, body: dict) -> dict:
        vid = self._video_id(vid)
        if body.get('approve') is not True:
            raise ReelError('updating a video needs your Approve')
        tags = body.get('tags')
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(',') if t.strip()]
        self.youtube().update_video(vid, title=body.get('title'), description=body.get('description'), tags=tags)
        data = {k: body[k] for k in ('title', 'description') if body.get(k) is not None}
        self.db.upsert_video(vid, {**data, **({'tags': tags} if tags is not None else {})})
        job = self.db.state(f'meta_job:{vid}')
        if job:
            try:
                if self.db.job(job)['status'] == 'draft':
                    self.db.update_job(job, status='applied')
            except ReelError:
                pass
        return {'ok': True}

    def video_item(self, vid: str) -> int:
        """The item behind a YouTube video (created on demand) so template thumbnails can be made for it."""
        vid = self._video_id(vid)
        t = self.db.one('SELECT * FROM targets WHERE external_id = ?', [vid])
        if t:
            return t['item_id']
        v = self.db.video(vid) or {}
        proj = youtube.project_for(self.db, vid, v.get('title', ''))
        if not proj:
            raise ReelError('no project folder found for this video: upload an image instead')
        iid = self.db.add_item(v.get('title') or vid, project=proj)
        tid = self.db.add_target(iid, 'youtube_long', status='Published')
        self.db.update_target(tid, external_id=vid, url=f'https://youtu.be/{vid}')
        return iid

    def make_video_thumbnail(self, vid: str, body: dict) -> dict:
        self.require_youtube()
        return self.start_thumbnail(self.video_item(vid), body)

    def set_video_thumbnail(self, vid: str, thumb_id: int) -> dict:
        vid = self._video_id(vid)
        th = self.db.thumbnail(thumb_id)
        self.youtube().set_thumbnail(vid, Path(th['path']))
        self.db.choose_thumbnail(thumb_id)
        return {'ok': True}

    def upload_thumbnail(self, vid: str, data: bytes) -> dict:
        from io import BytesIO

        from PIL import Image

        vid = self._video_id(vid)
        try:
            with Image.open(BytesIO(data)) as im:
                fmt, size = im.format, im.size
        except OSError as e:
            raise ReelError('that is not a JPG or PNG image') from e
        if fmt not in ('JPEG', 'PNG'):
            raise ReelError('use a JPG or PNG')
        d = home() / 'thumbnails' / 'youtube'
        d.mkdir(parents=True, exist_ok=True)
        path = d / f'{vid}-{int(time.time())}.{"png" if fmt == "PNG" else "jpg"}'
        path.write_bytes(data)
        self.youtube().set_thumbnail(vid, path)
        return {'ok': True, 'size': size, 'warning': '' if size == checks.THUMB_SIZE else
                f'{size[0]}x{size[1]}: 1280x720 looks best'}

    def start_thumbnail(self, item_id: int, body: dict) -> dict:
        db = self.db
        cfg = db.settings()['thumbnail']
        at = float(body.get('at', cfg.get('at', 5)))
        text, stamp, side = body.get('text', ''), body.get('stamp'), body.get('side')
        thumbnails.build_props(None, text, stamp=stamp or '', side=side or cfg.get('side') or 'left')
        thumbnails.source_video(db.item(item_id))
        job = agents.run_job(db, 'thumbnail', lambda log: thumbnails.make_thumbnail(db, item_id, at=at, text=text, stamp=stamp,
                                                                                    side=side), item_id=item_id)
        return {'job': job}

    def add_upload(self, body: dict) -> dict:
        self.require_youtube()
        f = (body.get('file') or '').strip()
        if not safe_media_path(f) or not f.startswith('output/'):
            raise ReelError('pick a finished video from output/')
        platform = body.get('platform') or 'youtube_long'
        if platform not in ('youtube_long', 'youtube_short'):
            raise ReelError('YouTube long video or Short')
        title = body.get('title') or Path(f).stem.replace('-', ' ').capitalize()
        iid = self.db.add_item(title, outputs=[f], targets=[{'platform': platform, 'file': f, 'status': 'Rendered'}])
        return self.item_view(iid)

    def draft_package(self, item_id: int, target_id: int) -> dict:
        it = self.db.item(item_id)
        t = self.db.target(target_id)
        return {'job': self.agent.submit('package', agents.package_prompt(it, t, self.db.package(target_id)),
                                         item_id=item_id, target_id=target_id)}

    def start_publish(self, target_id: int, body: dict) -> dict:
        db = self.db
        if body.get('confirm') is not True:
            raise ReelError('publishing needs the explicit confirmation')
        if not youtube.connected():
            raise ReelError('YouTube is not connected')
        failed = checks.blocking(checks.target_checks(db, target_id))
        if failed:
            raise ReelError('not ready yet: ' + '; '.join(c.label for c in failed))
        if body.get('schedule'):
            youtube.schedule_time(body['schedule'])
        t = db.target(target_id)
        job = agents.run_job(db, 'youtube_upload', lambda log: youtube.publish(
            db, self.youtube(), target_id, confirm=True, schedule=body.get('schedule') or None,
            privacy=body.get('privacy') or None, log=log), item_id=t['item_id'], target_id=target_id)
        return {'job': job}

    def make_idea(self, body: dict) -> dict:
        title = (body.get('title') or '').strip()
        proof = body.get('proof') or []
        notes = '\n'.join(f'- {p.get("title", "")} {p.get("url", "")} {p.get("views", "")}'.strip()
                          for p in proof if isinstance(p, dict))
        platform = 'youtube_short' if body.get('format') == 'short' else 'youtube_long'
        iid = self.db.add_item(title, idea=body.get('why') or '', pillar=IDEA_PILLAR, research=notes, targets=[platform])
        return self.db.item(iid)

    # --- YouTube connection ---
    def youtube_connect(self) -> dict:
        client = youtube.load_client()
        if not client:
            raise ReelError('paste the client JSON first (step 4)')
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
        try:
            self.sync()
        except ReelError:
            pass
        return 'connected'

    # --- Instagram actions ---
    def reel_action(self, reel_id: int, action: str, body: dict) -> dict:
        r = self.db.reel(reel_id)
        if action == 'approve':
            if r['status'] != 'canvas':
                raise ReelError('there is no canvas to approve yet')
            r = self.worker.enqueue(reel_id, 'render')
        elif action == 'change':
            if r['status'] != 'canvas':
                raise ReelError('changes are made on a canvas')
            if not (body.get('request') or '').strip():
                raise ReelError('type what should change')
            r = self.worker.enqueue(reel_id, 'change', body['request'])
        elif action == 'retry':
            if r['status'] != 'failed':
                raise ReelError('only a reel that went wrong can be tried again')
            r = self.worker.enqueue(reel_id, r['action'] or ('render' if r['rounds'] and r['name'] else 'edit'),
                                    r['request'])
        elif action == 'posted':
            r = reels.mark_posted(self.db, reel_id, body.get('url', ''))
        else:
            raise ReelError(f'unknown action {action}')
        return reels.view(self.db, r, self.worker)

    def delete_reel(self, reel_id: int) -> dict:
        r = self.db.reel(reel_id)
        if r['status'] in ('queued', 'working', 'rendering'):
            raise ReelError('wait until it finishes (or fails)')
        self.db.delete_reel(reel_id)
        return {'ok': True, 'note': f'removed from the list; the files stay in {r["project"]}/'}

    def settings_view(self) -> dict:
        s = self.db.settings()
        return {**s, **{f'{k}_text': shlex.join(s[k]) for k in ('agent_command', 'edit_agent_command')}}

    def save_settings(self, body: dict) -> dict:
        body = {k: v for k, v in body.items() if not k.endswith('_text')}
        for k in ('agent_command', 'edit_agent_command'):
            if isinstance(body.get(k), str):
                try:
                    body[k] = shlex.split(body[k])
                except ValueError as e:
                    raise ReelError(f'{k}: {e} (check the quotes)') from e
        self.db.save_settings(body)
        return self.settings_view()

    def set_autopilot(self, on) -> dict:
        self.db.save_settings({'autopilot': bool(on)})
        return {'autopilot': self.db.autopilot()}


# --- routes: (method, pattern, fn(app, match, body, query)) -----------------------------------------------------------

def _int(m, i=1) -> int:
    return int(m.group(i))


def _approve(app: App, job_id: int, body: dict) -> dict:
    return agents.approve(app.db, job_id, body.get('draft'))


ROUTES = [
    ('GET', r'/api/state', lambda a, m, b, q: a.state()),
    ('PUT', r'/api/autopilot', lambda a, m, b, q: a.set_autopilot(b.get('on'))),
    ('GET', r'/api/settings', lambda a, m, b, q: a.settings_view()),
    ('PUT', r'/api/settings', lambda a, m, b, q: a.save_settings(b)),
    ('GET', r'/api/profile', lambda a, m, b, q: profile.form(a.db)),
    ('POST', r'/api/profile', lambda a, m, b, q: profile.create(a.db, b) and profile.form(a.db)),
    ('PUT', r'/api/profile', lambda a, m, b, q: profile.update(a.db, b) and profile.form(a.db)),
    # YouTube
    ('GET', r'/api/youtube', lambda a, m, b, q: a.youtube_state()),
    ('GET', r'/api/youtube/overview', lambda a, m, b, q: a.youtube_overview()),
    ('POST', r'/api/youtube/client', lambda a, m, b, q: youtube.save_client(b.get('json', '')) and a.youtube_state()),
    ('POST', r'/api/youtube/connect', lambda a, m, b, q: a.youtube_connect()),
    ('POST', r'/api/youtube/disconnect', lambda a, m, b, q: youtube.OAuth(a.transport).disconnect() or a.youtube_state()),
    ('POST', r'/api/youtube/sync', lambda a, m, b, q: a.sync()),
    ('POST', r'/api/weekly/run', lambda a, m, b, q: a.weekly_review()),
    ('POST', r'/api/videos/([\w-]+)/generate', lambda a, m, b, q: a.generate_meta(m.group(1))),
    ('PUT', r'/api/videos/([\w-]+)', lambda a, m, b, q: a.update_meta(m.group(1), b)),
    ('POST', r'/api/videos/([\w-]+)/make-thumbnail', lambda a, m, b, q: a.make_video_thumbnail(m.group(1), b)),
    ('POST', r'/api/videos/([\w-]+)/use-thumbnail', lambda a, m, b, q: a.set_video_thumbnail(m.group(1), int(b.get('id')))),
    ('POST', r'/api/comments/draft', lambda a, m, b, q: a.draft_replies(b.get('ids'))),
    ('POST', r'/api/comments/([\w.-]+)/post', lambda a, m, b, q: comments.post_reply(a.db, a.youtube(), m.group(1), b.get('text', ''))),
    ('POST', r'/api/comments/([\w.-]+)/skip', lambda a, m, b, q: a.db.update_comment(m.group(1), status='skipped')),
    ('POST', r'/api/comments/([\w.-]+)/undo', lambda a, m, b, q: comments.undo(a.db, a.youtube(), m.group(1))),
    ('POST', r'/api/ideas/refresh', lambda a, m, b, q: a.refresh_ideas(b.get('topic') or '')),
    ('POST', r'/api/ideas/make', lambda a, m, b, q: a.make_idea(b)),
    ('POST', r'/api/uploads', lambda a, m, b, q: a.add_upload(b)),
    ('GET', r'/api/items/(\d+)', lambda a, m, b, q: a.item_view(_int(m))),
    ('PATCH', r'/api/items/(\d+)', lambda a, m, b, q: a.db.update_item(_int(m), **b) and a.item_view(_int(m))),
    ('DELETE', r'/api/items/(\d+)', lambda a, m, b, q: a.db.delete_item(_int(m)) or {'ok': True}),
    ('POST', r'/api/items/(\d+)/checklist', lambda a, m, b, q: a.db.set_check(_int(m), b.get('key', ''), bool(b.get('value')))
     and a.item_view(_int(m))),
    ('POST', r'/api/items/(\d+)/thumbnails', lambda a, m, b, q: a.start_thumbnail(_int(m), b)),
    ('POST', r'/api/items/(\d+)/draft', lambda a, m, b, q: a.draft_package(_int(m), int(b.get('target_id')))),
    ('PUT', r'/api/targets/(\d+)/package', lambda a, m, b, q: a.db.save_package(_int(m), **b)),
    ('POST', r'/api/targets/(\d+)/publish', lambda a, m, b, q: a.start_publish(_int(m), b)),
    ('POST', r'/api/thumbnails/(\d+)/choose', lambda a, m, b, q: a.db.choose_thumbnail(_int(m))),
    ('GET', r'/api/jobs/(\d+)', lambda a, m, b, q: a.db.job(_int(m))),
    ('POST', r'/api/jobs/(\d+)/approve', lambda a, m, b, q: _approve(a, _int(m), b)),
    ('POST', r'/api/jobs/(\d+)/reject', lambda a, m, b, q: agents.reject(a.db, _int(m))),
    ('POST', r'/api/tasks/(\d+)/done', lambda a, m, b, q: a.db.finish_task(_int(m), b.get('done', True)) or {'ok': True}),
    # Instagram
    ('GET', r'/api/instagram', lambda a, m, b, q: a.instagram()),
    ('POST', r'/api/reels/(\d+)/start', lambda a, m, b, q: a.start_reel(_int(m), b)),
    ('POST', r'/api/reels/(\d+)/(approve|change|retry|posted)', lambda a, m, b, q: a.reel_action(_int(m), m.group(2), b)),
    ('DELETE', r'/api/reels/(\d+)', lambda a, m, b, q: a.delete_reel(_int(m))),
]
ROUTES = [(meth, re.compile(f'^{pat}$'), fn) for meth, pat, fn in ROUTES]
RAW_ROUTES = [  # bodies that are files, streamed (not JSON)
    ('POST', re.compile(r'^/api/instagram/upload$'), 'ig_upload'),
    ('POST', re.compile(r'^/api/videos/([\w-]+)/thumbnail$'), 'yt_thumbnail'),
]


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
                return self.media((query.get('path') or [''])[0], bool(query.get('download')))
            if path == '/oauth/callback':
                return self.oauth(query)
            if path in STATIC_FILES:
                f = STATIC / STATIC_FILES[path]
                ctype = mimetypes.guess_type(f.name)[0] or 'application/octet-stream'
                text = f.read_text()
                if f.name == 'index.html' and not studio.PROFILE_FILE.exists():
                    text = text.replace('<body>', '<body data-welcome="1">', 1)  # no profile yet: the Welcome screen
                return self.send_text(200, text, f'{ctype}; charset=utf-8', {'Cache-Control': 'no-cache'})
            return self.send_json(404, {'error': 'not found'})
        except (BrokenPipeError, ConnectionResetError):
            return None

    def _length(self) -> int | None:
        try:
            return int(self.headers.get('Content-Length') or '')
        except ValueError:
            return None

    def raw(self, kind: str, m, query: dict) -> None:
        n = self._length()
        if n is None or n <= 0:
            return self.send_json(411, {'error': 'Content-Length needed'})
        try:
            if kind == 'yt_thumbnail':
                if n > MAX_THUMB:
                    return self.send_json(413, {'error': 'YouTube thumbnails must be under 2 MB'})
                return self.send_json(200, self.app.upload_thumbnail(m.group(1), self.rfile.read(n)))
            name = (query.get('name') or [''])[0]
            free = shutil.disk_usage(WORK).free
            if n > free - 2 * 1024 ** 3:
                return self.send_json(507, {'error': f'not enough disk space ({free / 1e9:.0f} GB free)'})
            r, dest = reels.new_reel(self.app.db, name)
            try:
                reels.save_stream(self.rfile, n, dest)
            except BaseException:
                self.app.db.delete_reel(r['id'])
                shutil.rmtree(dest.parent.parent, ignore_errors=True)
                raise
            return self.send_json(200, reels.view(self.app.db, self.app.db.reel(r['id']), self.app.worker))
        except ReelError as e:
            return self.send_json(400, {'error': str(e)})

    def api(self, method: str, path: str, query: dict) -> None:
        m = re.match(r'^/api/thumbnails/(\d+)/image$', path)
        if method == 'GET' and m:
            try:
                th = self.app.db.thumbnail(int(m.group(1)))
            except ReelError:
                return self.send_json(404, {'error': 'no such thumbnail'})
            return self.send_file(Path(th['path']))
        for meth, rx, kind in RAW_ROUTES:
            mm = rx.match(path)
            if mm and meth == method:
                return self.raw(kind, mm, query)
        body = {}
        if method in ('POST', 'PUT', 'PATCH'):
            n = self._length() or 0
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

    def media(self, rel_path: str, download: bool = False) -> None:
        p = safe_media_path(rel_path)
        if not p:
            return self.send_json(404, {'error': 'not found (only files inside output/ and work/)'})
        return self.send_file(p, download)

    def send_file(self, p: Path, download: bool = False) -> None:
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
        if download:
            safe = re.sub(r'[^\w.-]', '_', p.name)
            extra['Content-Disposition'] = f'attachment; filename="{safe}"'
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
                                  '<p><a href="/#/youtube">Back to the dashboard</a></p>', 'text/html; charset=utf-8')
        return self.send_text(302, '', extra={'Location': '/#/youtube'})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    app: App

    def __init__(self, port: int):
        super().__init__(('127.0.0.1', port), Handler)


def make_server(db: DB | None = None, port: int = DEFAULT_PORT, **kw) -> Server:
    """Bind 127.0.0.1:<port> (0 = any free port), then build the app with the real port (for CSRF origins)."""
    try:
        server = Server(port)
    except OSError as e:
        raise ReelError(f'port {port} is busy ({e.strerror}) - is the dashboard already running? Try --port') from e
    server.app = App(db or DB(), port=server.server_address[1], **kw)
    return server


def serve(port: int = DEFAULT_PORT, *, open_browser: bool = True, run_scheduler: bool = True) -> None:
    httpd = make_server(port=port)
    app = httpd.app
    sched = scheduler.Scheduler(app.db, app)
    if run_scheduler:
        sched.start()
    url = f'http://127.0.0.1:{app.port}/'
    print(f'Growth Studio dashboard: {url}  (data: {app.db.path}; autopilot {"on" if app.db.autopilot() else "off"}; '
          'Ctrl+C stops it)', flush=True)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        sched.stop()
        httpd.server_close()
