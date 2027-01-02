"""List views for the YouTube pages: the Videos grid (filter, search, sort, pages) and the Comments inbox (tabs with
counts, per-video filter). Pure functions over plain dicts, so the rules are easy to test.
"""
from __future__ import annotations

import math
import re

PER_PAGE = 12
SHORT_MAX_S = 180  # YouTube Shorts can be up to 3 minutes (since Oct 2024)
KINDS = ('all', 'long', 'short')
SORTS = ('newest', 'views', 'dropoff')
TABS = ('needs', 'questions', 'auto', 'done', 'skipped')


def video_kind(v: dict) -> str:
    """'short' for a YouTube Short (<= 3 min, or tagged #shorts), else 'long'."""
    dur = v.get('duration') or 0
    tagged = '#short' in f'{v.get("title") or ""} {v.get("description") or ""}'.lower()
    return 'short' if (0 < dur <= SHORT_MAX_S) or tagged else 'long'


def dropoff(v: dict) -> float:
    return max((d.get('drop') or 0 for d in v.get('drops') or []), default=0.0)


def filter_videos(videos: list[dict], *, kind: str = 'all', q: str = '', sort: str = 'newest', page: int = 1,
                  per_page: int = PER_PAGE) -> dict:
    kind = kind if kind in KINDS else 'all'
    sort = sort if sort in SORTS else 'newest'
    words = [w for w in re.split(r'\s+', (q or '').lower().strip()) if w]
    counts = {k: 0 for k in KINDS}
    rows = []
    for v in videos:
        k = video_kind(v)
        title = (v.get('title') or '').lower()
        if words and not all(w in title for w in words):
            continue
        counts['all'] += 1
        counts[k] += 1
        if kind in ('all', k):
            rows.append(v)
    key = {'newest': lambda v: v.get('published') or '', 'views': lambda v: v.get('views') or 0, 'dropoff': dropoff}[sort]
    rows.sort(key=key, reverse=True)
    pages = max(1, math.ceil(len(rows) / per_page))
    page = min(max(1, int(page or 1)), pages)
    return {'videos': rows[(page - 1) * per_page: page * per_page], 'total': len(rows), 'page': page, 'pages': pages,
            'counts': counts, 'kind': kind, 'sort': sort, 'q': q or ''}


def comment_tabs(c: dict) -> set[str]:
    """Which inbox tabs a comment shows under."""
    s = c.get('status')
    if s in ('new', 'draft'):
        return {'needs', 'questions'} if '?' in (c.get('text') or '') else {'needs'}
    if s == 'posted' and c.get('auto'):
        return {'auto'}
    if s in ('posted', 'answered'):
        return {'done'}
    if s == 'skipped':
        return {'skipped'}
    return set()


def comment_inbox(comments: list[dict], *, tab: str = 'needs', video: str = '', limit: int = 300) -> dict:
    tab = tab if tab in TABS else 'needs'
    counts = {t: 0 for t in TABS}
    per_video: dict[str, dict] = {}
    rows = []
    for c in comments:
        tabs = comment_tabs(c)
        if tab in tabs:
            vid = c.get('video_id') or ''
            v = per_video.setdefault(vid, {'id': vid, 'title': c.get('video_title') or vid, 'count': 0})
            v['count'] += 1
        if video and c.get('video_id') != video:
            continue
        for t in tabs:
            counts[t] += 1
        if tab in tabs:
            rows.append(c)
    rows.sort(key=lambda c: c.get('published_at') or '', reverse=True)  # newest first
    return {'comments': rows[:limit], 'total': len(rows), 'counts': counts, 'tab': tab, 'video': video,
            'videos': sorted(per_video.values(), key=lambda v: -v['count'])}
