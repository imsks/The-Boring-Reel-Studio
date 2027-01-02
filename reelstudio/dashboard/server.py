"""The dashboard server: stdlib ThreadingHTTPServer on 127.0.0.1 only.

  /                  the UI (static/index.html, app.js, style.css; no build step): YouTube | Instagram | Autopilot
  /api/*             JSON API (see docs/TECHNICAL.md §16)
  /media?path=...    previews/downloads, only files inside output/ and work/ (no traversal, Range support)
  /oauth/callback    Google's loopback redirect (state + PKCE)

Safety: the Host header must be 127.0.0.1/localhost (DNS rebinding), every state-changing request needs the header
`X-Reel: 1` and a same-origin Origin (CSRF), OAuth codes/tokens are never logged.
"""
from __future__ import annotations

import calendar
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
from . import checks, comments, designer, links, profile, reels, scheduler, thumbnails, views, youtube
from .db import CHECKLIST, DB, PLATFORMS, home

DEFAULT_PORT = 4750
STATIC = Path(__file__).parent / 'static'
STATIC_FILES = {'/': 'index.html', '/index.html': 'index.html', '/static/app.js': 'app.js', '/static/style.css': 'style.css'}
MEDIA_EXT = {'.mp4', '.mov', '.m4v', '.webm', '.jpg', '.jpeg', '.png', '.webp', '.gif', '.vtt', '.srt'}
MAX_BODY = 5 * 1024 * 1024
MAX_THUMB = 2 * 1024 * 1024
VIDEO_ID = re.compile(r'^[\w-]{6,20}$')
# a bare id or any youtu.be / watch?v= / shorts/ / live/ link
VIDEO_IN_URL = re.compile(r'(?:youtu\.be/|[?&]v=|/shorts/|/live/|^)([\w-]{11})(?![\w-])')
IDEA_PILLAR = 'from Ideas'
CSP = ("default-src 'self'; img-src 'self' data: https://i.ytimg.com; media-src 'self'; style-src 'self'; "
       "script-src 'self'; connect-src 'self'; frame-src https://www.youtube-nocookie.com; frame-ancestors 'none'; "
       "base-uri 'none'; form-action 'self'")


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
                                    'weekly_review': lambda job: None, 'thumb_text': lambda job: None})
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

    def _active(self) -> list[dict]:
        """Jobs still queued or running, so every page can show what is going on (and its progress)."""
        return [self.job_view(j) for j in self.db.q("SELECT * FROM jobs WHERE status IN ('queued', 'running') ORDER BY id")]

    def _upload_job(self, target_id: int) -> dict | None:
        j = self.db.one("SELECT * FROM jobs WHERE kind = 'youtube_upload' AND target_id = ? ORDER BY id DESC LIMIT 1", [target_id])
        return self.job_view(j) if j else None

    def video_view(self, v: dict) -> dict:
        db = self.db
        vid = v['id']
        out = {k: v.get(k) for k in ('id', 'title', 'published', 'views', 'likes', 'comments', 'ctr', 'impressions',
                                     'privacy', 'duration')}
        out['thumb'] = f'https://i.ytimg.com/vi/{vid}/mqdefault.jpg'
        out['leave'] = youtube.leave_point(v)
        out['watch_hours'] = round(((v.get('analytics') or {}).get('estimatedMinutesWatched') or 0) / 60, 1)
        out['project'] = youtube.project_for(db, vid, v.get('title', ''))
        out['kind'] = views.video_kind(v)
        t = db.one("SELECT * FROM targets WHERE external_id = ?", [vid])
        out['item_id'] = t['item_id'] if t else None
        chosen = db.chosen_thumbnail(t['item_id']) if t else None
        out['chosen_thumb'] = f'/api/thumbnails/{chosen["id"]}/image' if chosen else None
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
                            'platform': t['platform'], 'file': t['file'], 'file_exists': bool(t['file'] and safe_media_path(t['file'])),
                            'job': self._upload_job(t['id'])})
        published = []  # on YouTube (uploaded here or linked to a video you already had): the links stay one click away
        for t in db.q("SELECT t.*, i.title AS item_title FROM targets t JOIN items i ON i.id = t.item_id "
                      "WHERE t.platform LIKE 'youtube%' AND t.external_id != '' "
                      "ORDER BY coalesce(t.published_at, t.updated_at) DESC LIMIT 12"):
            published.append({'target_id': t['id'], 'item_id': t['item_id'], 'title': db.package(t['id'])['title'] or t['item_title'],
                              'platform': t['platform'], 'url': t['url'] or f'https://youtu.be/{t["external_id"]}',
                              'video_id': t['external_id'], 'status': t['status'], 'scheduled_at': t['scheduled_at'],
                              'job': self._upload_job(t['id'])})
        linked = {t['external_id'] for t in db.q("SELECT external_id FROM targets WHERE external_id != ''")}
        linkable = [{'id': v['id'], 'title': v.get('title') or v['id'], 'kind': views.video_kind(v), 'published': (v.get('published') or '')[:10]}
                    for v in vids if v['id'] not in linked][:40]
        return {
            'youtube': self.youtube_state(),
            'week': db.state('week'),
            'review': {'id': review['id'], 'at': review['finished_at'], 'actions': (review['result'] or {}).get('actions') or [],
                       'text': review['draft']} if review else None,
            'reminders': [t for t in db.tasks() if t['kind'] in ('reminder', 'post-publish') and t['due_at'] <= time.time()][:6],
            'needs': {'comments': len(db.comments(['new', 'draft'], limit=100000)),
                      'dropoff': [self.video_view(v) for v in sorted((v for v in vids if views.dropoff(v)), key=views.dropoff,
                                                                     reverse=True)[:3]],
                      'videos': len(vids)},
            'uploads': uploads,
            'published': published,
            'linkable': linkable,
            **ideas_view,
        }

    def dashboard(self) -> dict:
        """The home brief across both platforms: what needs you, this week vs the cadence goal, the latest posts."""
        db = self.db
        lt = time.localtime()
        week_start = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday - lt.tm_wday, 0, 0, 0, 0, 0, -1))  # Monday 00:00
        iso = lambda s: calendar.timegm(time.strptime(s[:19], '%Y-%m-%dT%H:%M:%S')) if s else 0  # noqa: E731
        vids = [v for v in db.videos() if v.get('privacy') == 'public']
        done = {'youtube_long': 0, 'youtube_short': 0, 'instagram_reel': 0}
        for v in vids:
            if iso(v.get('published')) >= week_start:
                done['youtube_short' if views.video_kind(v) == 'short' else 'youtube_long'] += 1
        rl = [reels.view(db, r, self.worker) for r in db.reels()]
        done['instagram_reel'] = sum(1 for r in rl if (r.get('posted_at') or 0) >= week_start)
        goal = db.settings()['cadence']
        by = lambda *st: [r for r in rl if r['status'] in st]  # noqa: E731
        connected = youtube.connected()
        waiting = db.q("SELECT t.file FROM targets t WHERE t.platform LIKE 'youtube%' AND t.external_id = ''")
        ready = sum(1 for t in waiting if t['file'] and safe_media_path(t['file']))
        needs = []

        def need(n, text, href, level='hot'):
            if n:
                needs.append({'n': n, 'text': text, 'href': href, 'level': level})

        need(len(by('canvas')), 'Reel canvases to approve', '#/instagram')
        need(len(by('failed')), 'Reels that failed', '#/instagram', 'bad')
        need(len(by('ready')), 'Reels ready to post on Instagram', '#/instagram')
        need(len(by('new')), 'Raw videos waiting to start', '#/instagram')
        need(ready, 'Videos ready to upload to YouTube', '#yt/upload')
        if connected:
            need(len(db.comments(['new', 'draft'], limit=100000)), 'Comments waiting for a reply', '#yt/comments')
            need(sum(1 for t in db.tasks() if t['kind'] in ('reminder', 'post-publish') and t['due_at'] <= time.time()),
                 'Reminders due', '#yt/overview', 'busy')
        latest = [{'platform': 'youtube_' + views.video_kind(v), 'title': v.get('title') or v['id'],
                   'url': f'https://youtu.be/{v["id"]}', 'at': iso(v.get('published')), 'views': v.get('views')}
                  for v in sorted(vids, key=lambda v: v.get('published') or '', reverse=True)[:8]]
        latest += [{'platform': 'instagram_reel', 'title': (r.get('idea') or '').split('\n')[0][:80] or r.get('name') or r.get('raw_name') or 'Reel',
                    'url': r['posted_url'], 'at': r.get('posted_at') or 0, 'views': None} for r in rl if r.get('posted_url')]
        return {
            'youtube': {'connected': connected, 'channel': db.state('youtube_channel'), 'last_sync': db.state('last_sync'),
                        'week': db.state('week') if connected else None},
            'instagram': {'working': len(by('queued', 'working', 'rendering')), 'canvas': len(by('canvas')),
                          'ready': len(by('ready')), 'posted': len(by('posted')), 'accounts': db.settings()['instagram_accounts']},
            'cadence': {k: {'goal': goal.get(k, 0), 'done': done[k]} for k in done},
            'needs': needs,
            'latest': sorted(latest, key=lambda x: x['at'], reverse=True)[:8],
            'active': self._active(),
        }

    def link_target(self, target_id: int, body: dict) -> dict:
        """A waiting YouTube entry that is already on the channel: link it to that video (it moves to Published)."""
        t = self.db.target(target_id)
        if not t['platform'].startswith('youtube'):
            raise ReelError('only YouTube entries link to a YouTube video')
        m = VIDEO_IN_URL.search((body.get('video') or '').strip())
        if not m:
            raise ReelError('pick a video, or paste its link (youtu.be/…, youtube.com/watch?v=…, /shorts/…)')
        vid = m.group(1)
        other = self.db.one("SELECT id FROM targets WHERE external_id = ? AND id != ?", [vid, target_id])
        if other:
            raise ReelError('that video is already linked to another entry')
        v = self.db.video(vid) or {}
        when = calendar.timegm(time.strptime(v['published'][:19], '%Y-%m-%dT%H:%M:%S')) if v.get('published') else None
        return self.db.mark_published(target_id, f'https://youtu.be/{vid}', published_at=when, external_id=vid)

    def delete_target(self, target_id: int) -> dict:
        """Drop one platform entry; the item goes too when nothing else is left on it (files stay in work/ and output/)."""
        t = self.db.target(target_id)
        j = self._upload_job(target_id)
        if j and j['status'] in ('queued', 'running'):
            raise ReelError('it is uploading right now')
        self.db.delete_target(target_id)
        if not self.db.item(t['item_id'])['targets']:
            self.db.delete_item(t['item_id'])
        return {'ok': True}

    def videos_page(self, query: dict) -> dict:
        self.require_youtube()
        one = lambda k, d='': (query.get(k) or [d])[0]  # noqa: E731
        try:
            page = int(one('page', '1'))
        except ValueError:
            page = 1
        res = views.filter_videos(self.db.videos(), kind=one('kind', 'all'), q=one('q'), sort=one('sort', 'newest'), page=page)
        res['videos'] = [self.video_view(v) for v in res['videos']]
        return res

    def comments_page(self, query: dict) -> dict:
        self.require_youtube()
        one = lambda k, d='': (query.get(k) or [d])[0]  # noqa: E731
        res = views.comment_inbox(self.db.comments(limit=100000), tab=one('tab', 'needs'), video=one('video'))
        for c in res['comments']:
            c['simple'] = comments.classify(c.get('text') or '')[0] == 'simple'
        return res

    def bulk_post(self, body: dict) -> dict:
        """Approve several drafted replies at once (the UI confirms first)."""
        if body.get('confirm') is not True:
            raise ReelError('posting several replies needs your confirmation')
        ids = [str(i) for i in body.get('ids') or []][:100]
        if not ids:
            raise ReelError('select some comments first')
        yt = self.youtube()
        posted, failed = [], []
        for cid in ids:
            try:
                c = self.db.comment(cid)
                if c['status'] not in ('new', 'draft') or not (c['draft'] or '').strip():
                    raise ReelError('no draft to post')
                comments.post_reply(self.db, yt, cid, c['draft'])
                posted.append(cid)
            except ReelError as e:
                failed.append({'id': cid, 'error': str(e)})
        return {'posted': posted, 'failed': failed}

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
            t['upload'] = self._upload_job(t['id'])
            if t['platform'].startswith('youtube'):
                t['links'] = links.catalog(db, item_id, exclude_target=t['id'])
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

    def video_meta(self, vid: str) -> dict:
        """What the editor shows: the video's current title/description/tags straight from YouTube + the last AI draft."""
        self.require_youtube()
        vid = self._video_id(vid)
        sn = self.youtube().snippet(vid)
        cur = {'title': sn.get('title', ''), 'description': sn.get('description', ''), 'tags': sn.get('tags') or [],
               'category': sn.get('categoryId', '')}
        self.db.upsert_video(vid, {'title': cur['title'], 'description': cur['description'], 'tags': cur['tags']})
        job_id = self.db.state(f'meta_job:{vid}')
        job = None
        if job_id:
            try:
                job = self.job_view(self.db.job(job_id))
            except ReelError:
                job = None
        return {'current': cur, 'job': job, 'checks': self.meta_checks(cur), 'links': links.catalog(self.db, exclude_video=vid),
                'note': 'The video file itself cannot be replaced through the YouTube API (only title, description, '
                        'tags and thumbnail).'}

    @staticmethod
    def meta_checks(body: dict) -> list[dict]:
        title, desc = body.get('title') or '', body.get('description') or ''
        def check(id_, label, result, required=True):
            ok, detail = result
            return checks.Check(id_, label, bool(ok), required, detail)

        out = [check('title', 'Title ≤ 60 characters', checks.title_check(title)),
               check('hook', 'A hook in the first 150 characters', checks.hook_check(desc)),
               check('notes', 'No notes or placeholders left in the text', checks.notes_check(f'{title}\n{desc}'))]
        if checks.parse_chapters(desc):
            out.append(check('chapters', 'Chapters from 0:00, ≥ 3, each ≥ 10 s', checks.chapters_check(desc)))
        else:
            out.append(check('chapters', 'Chapters (help people jump and rank in search)', (False, 'none in the description'),
                             required=False))
        return [c.as_dict() for c in out]

    def improve_video(self, vid: str) -> dict:
        """Agent draft: better title, description (hook + chapters + hashtags) and tags, from the transcript."""
        self.require_youtube()
        vid = self._video_id(vid)
        if self.agent.busy('video_improve') and self.db.state(f'meta_job:{vid}'):
            j = self.db.job(self.db.state(f'meta_job:{vid}'))
            if j['status'] in ('queued', 'running'):
                raise ReelError('the AI is already working on this video')
        yt = self.youtube()

        def prepare(log) -> str:
            sn = yt.snippet(vid)
            v = {**(self.db.video(vid) or {}), 'title': sn.get('title', ''), 'description': sn.get('description', ''),
                 'tags': sn.get('tags') or []}
            log('getting the transcript…')
            text, source = youtube.video_transcript(self.db, yt, vid, v['title'])
            log(f'transcript: {source}' if text else f'no transcript: {source} - using the title and description only')
            self.db.set_state(f'meta_src:{vid}', source if text else f'none ({source})')
            return agents.improve_prompt(v, text, source, links.prompt_block(links.catalog(self.db, exclude_video=vid)))

        job = self.agent.submit('video_improve', '', prepare=prepare)
        self.db.set_state(f'meta_job:{vid}', job)
        return {'job': job}

    def update_meta(self, vid: str, body: dict) -> dict:
        vid = self._video_id(vid)
        if body.get('approve') is not True:
            raise ReelError('updating a video needs your Approve')
        tags = body.get('tags')
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(',') if t.strip()]
        ok, why = checks.notes_check(f'{body.get("title") or ""}\n{body.get("description") or ""}')
        if not ok:
            raise ReelError(f'the text still has a note for you, not for viewers - {why}')
        yt = self.youtube()
        yt.update_video(vid, title=body.get('title'), description=body.get('description'), tags=tags)
        data = {k: body[k] for k in ('title', 'description') if body.get(k) is not None}
        self.db.upsert_video(vid, {**data, **({'tags': tags} if tags is not None else {})})
        if body.get('thumbnail_id'):
            th = self.db.thumbnail(int(body['thumbnail_id']))
            yt.set_thumbnail(vid, Path(th['path']))
            self.db.choose_thumbnail(th['id'])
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

    def draft_package(self, item_id: int, target_id: int) -> dict:
        it = self.db.item(item_id)
        t = self.db.target(target_id)
        return {'job': self.agent.submit('package', agents.package_prompt(
            it, t, self.db.package(target_id), links.prompt_block(links.catalog(self.db, item_id, exclude_target=target_id))),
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

    # --- thumbnail designer ---
    def designer_context(self, query: dict) -> dict:
        vid = (query.get('video') or [''])[0]
        if vid:
            self.require_youtube()
            item_id = self.video_item(vid)
        else:
            item_id = int((query.get('item') or ['0'])[0])
        it = self.db.item(item_id)
        accent, _ = designer.brand()
        thumbs = [{**th, 'url': f'/api/thumbnails/{th["id"]}/image', 'ok': (th['width'], th['height']) == checks.THUMB_SIZE
                   and (th['bytes'] or 0) < checks.THUMB_MAX_BYTES} for th in self.db.thumbnails(item_id)[:12]]
        return {'item_id': item_id, 'video': vid or None, 'title': it['title'], 'sources': designer.frame_sources(it),
                'photos': designer.list_photos(), 'rembg': designer.rembg_available(), 'layouts': designer.LAYOUTS,
                'accent': accent, 'thumbs': thumbs}

    def suggest_text(self, item_id: int) -> dict:
        it = self.db.item(item_id)
        words = ''
        if it.get('project') and (ROOT / it['project'] / 'words.txt').is_file():
            words = (ROOT / it['project'] / 'words.txt').read_text(errors='replace')
        return {'job': self.agent.submit('thumb_text', agents.thumb_text_prompt(it['title'], words, it.get('blueprint') or ''),
                                         item_id=item_id)}

    def design_render(self, body: dict) -> dict:
        item_id = int(body.get('item_id'))
        self.db.item(item_id)
        text, stamp = body.get('text') or '', (body.get('stamp') or '').strip()
        thumbnails.build_props(None, text, stamp=stamp)  # validate before starting the job
        photo = body.get('photo') or None
        if photo:
            designer.photo_path(photo)
        layouts = [x for x in body.get('layouts') or [] if x in designer.LAYOUTS]
        return {'job': agents.run_job(self.db, 'thumbnail_variants', lambda log: designer.render_variants(
            self.db, item_id, photo=photo, use_cutout=bool(body.get('cutout')), text=text, stamp=stamp, layouts=layouts,
            log=log), item_id=item_id)}

    def photo_frame(self, body: dict) -> dict:
        p = safe_media_path(body.get('path') or '')
        if not p or p.suffix.lower() not in ('.mp4', '.mov', '.m4v', '.webm'):
            raise ReelError('pick a video inside output/ or work/')
        return designer.save_frame(p, float(body.get('at') or 0))

    def start_cutout(self, pid: str) -> dict:
        designer.photo_path(pid)
        if designer.photo_path(pid, True).is_file():
            return {'cached': True, 'photo': designer.photo_info(pid)}
        if not designer.rembg_available():
            raise ReelError('background removal is not installed: press Install')
        return {'job': agents.run_job(self.db, 'cutout', lambda log: {'path': str(designer.cutout(pid, log=log))})}

    def install_rembg(self) -> dict:
        if designer.rembg_available():
            return {'installed': True}
        if self.db.q("SELECT id FROM jobs WHERE kind = 'install_rembg' AND status = 'running'"):
            raise ReelError('already installing')
        cmd = designer.install_cmd()

        def work(log):
            import subprocess as sp

            log('$ ' + ' '.join(cmd[-3:]))
            r = sp.run(cmd, capture_output=True, text=True, timeout=1800)
            log((r.stdout or '')[-1500:] + (r.stderr or '')[-1500:])
            if r.returncode:
                raise ReelError('the install failed; see the log')
            return {'installed': designer.rembg_available()}

        return {'job': agents.run_job(self.db, 'install_rembg', work)}

    def cancel_job(self, job_id: int) -> dict:
        return self.job_view(self.agent.cancel(job_id))

    @staticmethod
    def job_view(j: dict) -> dict:
        log = [ln for ln in (j.get('log') or '').strip().splitlines() if not ln.startswith('$ ')]
        now = time.time()
        return {'id': j['id'], 'kind': j['kind'], 'status': j['status'], 'item_id': j.get('item_id'),
                'target_id': j.get('target_id'), 'result': j.get('result') or {}, 'draft': j.get('draft') or '',
                'created_at': j.get('created_at'), 'started_at': j.get('started_at'), 'finished_at': j.get('finished_at'),
                'elapsed': round((j.get('finished_at') or now) - (j.get('started_at') or j.get('created_at') or now)),
                'last': log[-1][:200] if log else '', 'log_tail': '\n'.join(log[-12:])}

    def pulse(self, query: dict) -> dict:
        """Cheap change stamps: the UI re-renders only the parts whose stamp changed, and the jobs it watches."""
        db = self.db
        ids = [int(x) for x in ((query.get('jobs') or [''])[0]).split(',') if x.isdigit()][:50]
        jobs = {}
        for i in ids:
            try:
                jobs[i] = self.job_view(db.job(i))
            except ReelError:
                pass

        def stamp(sql: str) -> str:
            r = db.one(sql)
            return '|'.join(str(v) for v in (r or {}).values())

        latest = lambda kind: stamp(f"SELECT max(id), max(coalesce(finished_at, 0)) FROM jobs WHERE kind = '{kind}'")  # noqa: E731
        return {
            'autopilot': db.autopilot(), 'busy': self._busy(), 'jobs': jobs, 'active': self._active(),
            'stamps': {
                'week': f'{db.state("last_sync")}|{latest("weekly_review")}|{stamp("SELECT count(*), max(done) FROM tasks")}',
                'videos': f'{db.state("last_sync")}|{stamp("SELECT count(*), max(updated_at) FROM videos")}',
                'uploads': stamp("SELECT count(*), max(updated_at) FROM targets") + latest('package') + latest('youtube_upload'),
                'comments': stamp("SELECT count(*), max(updated_at) FROM comments") + latest('comment_replies'),
                'ideas': latest('ideas') + stamp(f"SELECT count(*) FROM items WHERE pillar = '{IDEA_PILLAR}'"),
                'reels': {str(r['id']): f'{r["status"]}|{r["updated_at"]}|{len(r["rounds"] or [])}' for r in db.reels()},
            },
        }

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
    ('GET', r'/api/dashboard', lambda a, m, b, q: a.dashboard()),
    ('GET', r'/api/youtube/overview', lambda a, m, b, q: a.youtube_overview()),
    ('POST', r'/api/youtube/client', lambda a, m, b, q: youtube.save_client(b.get('json', '')) and a.youtube_state()),
    ('POST', r'/api/youtube/connect', lambda a, m, b, q: a.youtube_connect()),
    ('POST', r'/api/youtube/disconnect', lambda a, m, b, q: youtube.OAuth(a.transport).disconnect() or a.youtube_state()),
    ('POST', r'/api/youtube/sync', lambda a, m, b, q: a.sync()),
    ('POST', r'/api/weekly/run', lambda a, m, b, q: a.weekly_review()),
    ('GET', r'/api/pulse', lambda a, m, b, q: a.pulse(q)),
    ('GET', r'/api/youtube/videos', lambda a, m, b, q: a.videos_page(q)),
    ('GET', r'/api/youtube/comments', lambda a, m, b, q: a.comments_page(q)),
    ('POST', r'/api/comments/bulk-post', lambda a, m, b, q: a.bulk_post(b)),
    ('GET', r'/api/videos/([\w-]+)/meta', lambda a, m, b, q: a.video_meta(m.group(1))),
    ('POST', r'/api/videos/([\w-]+)/(?:improve|generate)', lambda a, m, b, q: a.improve_video(m.group(1))),
    ('POST', r'/api/meta-checks', lambda a, m, b, q: a.meta_checks(b)),
    ('GET', r'/api/designer', lambda a, m, b, q: a.designer_context(q)),
    ('POST', r'/api/designer/suggest', lambda a, m, b, q: a.suggest_text(int(b.get('item_id')))),
    ('POST', r'/api/designer/render', lambda a, m, b, q: a.design_render(b)),
    ('GET', r'/api/photos', lambda a, m, b, q: designer.list_photos()),
    ('POST', r'/api/photos/frame', lambda a, m, b, q: a.photo_frame(b)),
    ('DELETE', r'/api/photos/([0-9a-f]{12})', lambda a, m, b, q: designer.delete_photo(m.group(1)) or {'ok': True}),
    ('POST', r'/api/photos/([0-9a-f]{12})/cutout', lambda a, m, b, q: a.start_cutout(m.group(1))),
    ('POST', r'/api/rembg/install', lambda a, m, b, q: a.install_rembg()),
    ('POST', r'/api/jobs/(\d+)/cancel', lambda a, m, b, q: a.cancel_job(_int(m))),
    ('PUT', r'/api/videos/([\w-]+)', lambda a, m, b, q: a.update_meta(m.group(1), b)),
    ('POST', r'/api/videos/([\w-]+)/make-thumbnail', lambda a, m, b, q: a.make_video_thumbnail(m.group(1), b)),
    ('POST', r'/api/videos/([\w-]+)/use-thumbnail', lambda a, m, b, q: a.set_video_thumbnail(m.group(1), int(b.get('id')))),
    ('POST', r'/api/comments/draft', lambda a, m, b, q: a.draft_replies(b.get('ids'))),
    ('POST', r'/api/comments/([\w.-]+)/post', lambda a, m, b, q: comments.post_reply(a.db, a.youtube(), m.group(1), b.get('text', ''))),
    ('POST', r'/api/comments/([\w.-]+)/skip', lambda a, m, b, q: a.db.update_comment(m.group(1), status='skipped')),
    ('POST', r'/api/comments/([\w.-]+)/undo', lambda a, m, b, q: comments.undo(a.db, a.youtube(), m.group(1))),
    ('POST', r'/api/ideas/refresh', lambda a, m, b, q: a.refresh_ideas(b.get('topic') or '')),
    ('POST', r'/api/ideas/make', lambda a, m, b, q: a.make_idea(b)),
    ('GET', r'/api/items/(\d+)', lambda a, m, b, q: a.item_view(_int(m))),
    ('PATCH', r'/api/items/(\d+)', lambda a, m, b, q: a.db.update_item(_int(m), **b) and a.item_view(_int(m))),
    ('DELETE', r'/api/items/(\d+)', lambda a, m, b, q: a.db.delete_item(_int(m)) or {'ok': True}),
    ('POST', r'/api/items/(\d+)/checklist', lambda a, m, b, q: a.db.set_check(_int(m), b.get('key', ''), bool(b.get('value')))
     and a.item_view(_int(m))),
    ('POST', r'/api/items/(\d+)/thumbnails', lambda a, m, b, q: a.start_thumbnail(_int(m), b)),
    ('POST', r'/api/items/(\d+)/draft', lambda a, m, b, q: a.draft_package(_int(m), int(b.get('target_id')))),
    ('PUT', r'/api/targets/(\d+)/package', lambda a, m, b, q: a.db.save_package(_int(m), **b)),
    ('POST', r'/api/targets/(\d+)/publish', lambda a, m, b, q: a.start_publish(_int(m), b)),
    ('POST', r'/api/targets/(\d+)/link', lambda a, m, b, q: a.link_target(_int(m), b)),
    ('DELETE', r'/api/targets/(\d+)', lambda a, m, b, q: a.delete_target(_int(m))),
    ('POST', r'/api/thumbnails/(\d+)/choose', lambda a, m, b, q: a.db.choose_thumbnail(_int(m))),
    ('GET', r'/api/jobs/(\d+)', lambda a, m, b, q: a.job_view(a.db.job(_int(m)))),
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
    ('POST', re.compile(r'^/api/photos/upload$'), 'photo'),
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
            if kind == 'photo':
                name = (query.get('name') or [''])[0]
                return self.send_json(200, designer.save_upload(self.rfile, n, name))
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
        m = re.match(r'^/api/photos/([0-9a-f]{12})/image$', path)
        if method == 'GET' and m:
            try:
                return self.send_file(designer.photo_path(m.group(1), bool(query.get('cut'))))
            except ReelError:
                return self.send_json(404, {'error': 'no such photo'})
        if method == 'GET' and path == '/api/designer/frame':
            p = safe_media_path((query.get('path') or [''])[0])
            if not p:
                return self.send_json(404, {'error': 'only videos inside output/ and work/'})
            try:
                data = designer.frame_preview(p, float((query.get('at') or ['0'])[0]))
            except (ReelError, ValueError) as e:
                return self.send_json(400, {'error': str(e)})
            self._headers(200, 'image/jpeg', len(data), {'Cache-Control': 'max-age=600'})
            if self.command != 'HEAD':
                self.wfile.write(data)
            return None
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

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, TimeoutError)):
            return  # the browser closed a video/image request early: not an error
        super().handle_error(request, client_address)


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
    print(f'The Boring Content Studio dashboard: {url}  (data: {app.db.path}; autopilot {"on" if app.db.autopilot() else "off"}; '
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
