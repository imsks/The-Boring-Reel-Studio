"""What the always-on daemon does by itself: YouTube sync every 6 h, the weekly Analyst + Mentor review (Sunday) and
reminders (storyboard waiting, comments unanswered > 24 h, CTR < 3 % after 48 h, a video at 2x the channel median).
Post-publish tasks (24 h / 48 h / 7 d) are created when a target is published (db.mark_published).
"""
from __future__ import annotations

import statistics
import threading
import time
from collections.abc import Callable
from datetime import date

from . import youtube
from .agent import AgentRunner, run_job, weekly_prompt
from .db import DB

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
    for v in videos:
        old = [c for c in v.get('unanswered') or [] if youtube._ts(c.get('at') or '') and now - youtube._ts(c['at']) > 86400]
        if old:
            new.append(db.add_task(f'{len(old)} comment(s) unanswered for > 24 h on "{v.get("title", v["id"])}"', now,
                                   kind='reminder', key=f'comments:{v["id"]}:{time.strftime("%Y-%m-%d", time.localtime(now))}'))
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


class Scheduler:
    def __init__(self, db: DB, agent: AgentRunner, *, connected: Callable[[], bool] = youtube.connected,
                 client: Callable[[], youtube.YouTube] | None = None):
        self.db, self.agent, self.connected = db, agent, connected
        self.client = client or (lambda: youtube.client_for(db))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def tick(self, now: float | None = None, background: bool = True) -> list[str]:
        now = now or time.time()
        ran = []
        if self.connected() and now - float(self.db.state('last_sync', 0) or 0) >= SYNC_EVERY:
            self.db.set_state('last_sync', now)  # also on failure: retry in 6 h, not every minute
            run_job(self.db, 'youtube_sync', lambda log: youtube.sync(self.db, self.client(), log=log), background=background)
            ran.append('sync')
        wk = week_key(now)
        if time.localtime(now).tm_wday == 6 and self.db.state('last_weekly') != wk:
            self.db.set_state('last_weekly', wk)
            self.agent.submit('weekly_review', weekly_prompt(weekly_summary(self.db, now)), start=background)
            ran.append('weekly')
        if reminders(self.db, now):
            ran.append('reminders')
        return ran

    def start(self) -> None:
        def loop():
            while not self._stop.is_set():
                try:
                    self.tick()
                except Exception as e:  # never let one bad tick stop the daemon
                    print(f'scheduler: {e}', flush=True)
                self._stop.wait(TICK)

        self._thread = threading.Thread(target=loop, name='scheduler', daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
