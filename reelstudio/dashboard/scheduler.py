"""Autopilot (only while it is ON): YouTube sync every 6 h + reply drafts for new comments (simple ones auto-posted, see
comments.py), the weekly review + ideas (Sunday), dropped Instagram videos taken up to the canvas, and reminders
(comments unanswered > 24 h, CTR < 3 % after 48 h, a video at 2x the channel median). Post-publish tasks (24 h / 48 h /
7 d) are created when something is published (db.mark_published).
"""
from __future__ import annotations

import statistics
import threading
import time
from collections.abc import Callable
from datetime import date
from typing import Protocol

from ..studio import ReelError
from . import youtube
from .db import DB
from .reels import AUTO_START_AFTER

SYNC_EVERY = 6 * 3600
TICK = 60
CTR_MIN = 0.03


def week_key(t: float) -> str:
    iso = date.fromtimestamp(t).isocalendar()
    return f'{iso[0]}-W{iso[1]:02d}'


def week_start(t: float) -> float:
    lt = time.localtime(t)
    midnight = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
    return midnight - lt.tm_wday * 86400


def cadence(db: DB, now: float | None = None) -> dict:
    """Published this week per platform vs the goals in Settings."""
    now = now or time.time()
    goals = db.settings()['cadence']
    since = week_start(now)
    done = {p: 0 for p in goals}
    for t in db.q('SELECT platform FROM targets WHERE published_at >= ?', [since]):
        done[t['platform']] = done.get(t['platform'], 0) + 1
    return {p: {'goal': goals.get(p, 0), 'done': done.get(p, 0)} for p in sorted(set(goals) | set(done))}


def reminders(db: DB, now: float | None = None) -> list[int]:
    now = now or time.time()
    new: list[int | None] = []
    items = {it['id']: it for it in db.items()}
    for task in db.q("SELECT id, target_id FROM tasks WHERE done = 0 AND key LIKE 'storyboard:%'"):
        t = db.one('SELECT status FROM targets WHERE id = ?', [task['target_id']])
        if not t or t['status'] != 'Storyboard':
            db.finish_task(task['id'])  # approved or moved on: the reminder is obsolete
    for t in db.q("SELECT * FROM targets WHERE status = 'Storyboard'"):
        title = items.get(t['item_id'], {}).get('title', '')
        new.append(db.add_task(f'Storyboard waiting for your approval: {title}', now, item_id=t['item_id'], target_id=t['id'],
                               kind='reminder', key=f'storyboard:{t["id"]}:{t["updated_at"]:.0f}'))
    videos = db.videos()
    waiting = [c for c in db.comments(['new', 'draft']) if youtube._ts(c['published_at']) and now - youtube._ts(c['published_at']) > 86400]
    if waiting:
        new.append(db.add_task(f'{len(waiting)} comment(s) waiting for a reply for more than a day', now, kind='reminder',
                               key=f'comments:{time.strftime("%Y-%m-%d", time.localtime(now))}'))
    for t in db.q("SELECT * FROM targets WHERE platform = 'youtube_long' AND external_id != '' AND published_at IS NOT NULL"):
        v = db.video(t['external_id']) or {}
        if now - t['published_at'] >= 48 * 3600 and v.get('ctr') is not None and v['ctr'] < CTR_MIN:
            new.append(db.add_task(f'CTR {v["ctr"] * 100:.1f}% after 48 h: swap the thumbnail '
                                   f'(Test & Compare in YouTube Studio)', now, item_id=t['item_id'], target_id=t['id'],
                                   kind='reminder', key=f'ctr:{t["id"]}'))
    views = [v.get('views', 0) for v in videos if v.get('views') is not None]
    med = statistics.median(views) if views else 0
    for v in videos:
        age = now - youtube._ts(v.get('published') or '')
        if med and age <= 48 * 3600 and v.get('views', 0) >= 2 * med:
            new.append(db.add_task(f'"{v.get("title", v["id"])}" is at {v["views"] / med:.1f}x the channel median: '
                                   'make a follow-up or a Short now', now, kind='reminder', key=f'outlier:{v["id"]}'))
    return [n for n in new if n]


def weekly_summary(db: DB, now: float | None = None) -> dict:
    now = now or time.time()
    vids = sorted(db.videos(), key=lambda v: v.get('published') or '', reverse=True)[:12]
    ig = []
    for t in db.q("SELECT * FROM targets WHERE platform = 'instagram_reel' AND published_at IS NOT NULL "
                  'ORDER BY published_at DESC LIMIT 20'):
        m = db.latest_metrics(t['id'])
        ig.append({'item': db.item(t['item_id'])['title'], 'account': t['account'], 'url': t['url'],
                   'metrics': (m or {}).get('data')})
    return {
        'channel': db.state('youtube_channel'),
        'videos': [{k: v.get(k) for k in ('title', 'published', 'duration', 'views', 'ctr', 'impressions', 'analytics', 'drops')}
                   for v in vids],
        'instagram': ig,
        'cadence': cadence(db, now),
        'pipeline': [{'title': it['title'], 'targets': [(t['platform'], t['status']) for t in it['targets']]} for it in db.items()[:30]],
        'open_tasks': len(db.tasks()),
    }


class Actions(Protocol):
    """What the scheduler asks the app to do (server.App implements it; tests pass a fake)."""

    def sync(self) -> object: ...
    def draft_replies(self) -> object: ...
    def weekly_review(self) -> object: ...
    def refresh_ideas(self) -> object: ...
    def start_reel(self, reel_id: int) -> object: ...


class Scheduler:
    """Autopilot: every minute, only while Settings "autopilot" is on. It syncs, drafts and prepares canvases; it never
    uploads, posts a non-simple reply or renders a final video (those wait for a click)."""

    def __init__(self, db: DB, actions: Actions, *, connected: Callable[[], bool] = youtube.connected):
        self.db, self.actions, self.connected = db, actions, connected
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @staticmethod
    def _do(fn, *args) -> None:
        try:
            fn(*args)
        except ReelError as e:  # e.g. already running: try again next time
            print(f'autopilot: {e}', flush=True)

    def tick(self, now: float | None = None) -> list[str]:
        if not self.db.autopilot():
            return []
        now = now or time.time()
        ran = []
        if self.connected():
            if now - float(self.db.state('last_sync', 0) or 0) >= SYNC_EVERY:
                self.db.set_state('last_sync', now)  # also on failure: retry in 6 h, not every minute
                self._do(self.actions.sync)  # drafts replies for the new comments when it ends
                ran.append('sync')
            elif self.db.comments(['new']) and now - float(self.db.state('last_drafts', 0) or 0) >= 3600:
                self.db.set_state('last_drafts', now)
                self._do(self.actions.draft_replies)
                ran.append('replies')
        wk = week_key(now)
        if time.localtime(now).tm_wday == 6 and self.db.state('last_weekly') != wk:
            self.db.set_state('last_weekly', wk)
            if self.connected():
                self._do(self.actions.weekly_review)
            self._do(self.actions.refresh_ideas)
            ran.append('weekly')
        for r in self.db.q("SELECT id, created_at FROM reels WHERE status = 'new'"):
            if now - (r['created_at'] or now) >= AUTO_START_AFTER:
                self._do(self.actions.start_reel, r['id'])
                ran.append(f'reel {r["id"]}')
        if reminders(self.db, now):
            ran.append('reminders')
        return ran

    def start(self) -> None:
        def loop():
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception as e:  # never let one bad tick stop the daemon
                    print(f'autopilot: {e}', flush=True)
                self._stop.wait(TICK)

        self._thread = threading.Thread(target=loop, name='autopilot', daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
