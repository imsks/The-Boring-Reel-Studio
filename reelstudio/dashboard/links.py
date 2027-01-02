"""Real links for descriptions: your fixed block (Settings) + this video's other posts + the channel's recent videos.

The packager may only use these (an invented "[LINK: ...]" is blocked by the checks), and the editors offer them as
one-click inserts.
"""
from __future__ import annotations

from . import views

PLATFORM = {'youtube_long': 'Long video', 'youtube_short': 'Short', 'instagram_reel': 'Reel'}
RECENT = 15


def catalog(db, item_id: int | None = None, *, exclude_target: int | None = None, exclude_video: str = '') -> dict:
    related: list[dict] = []
    if item_id:
        it = db.item(item_id)
        for t in it['targets']:
            if t.get('url') and t['id'] != exclude_target:
                related.append({'label': f'{PLATFORM.get(t["platform"], t["platform"])}: {it["title"]}', 'url': t['url']})
        seen = {x['url'] for x in related}
        for r in db.reels():
            if r.get('item_id') == item_id and r.get('posted_url') and r['posted_url'] not in seen:
                related.append({'label': f'Reel {r.get("account") or ""}'.strip(), 'url': r['posted_url']})
    linked = {exclude_video} | {x['url'].rsplit('/', 1)[-1] for x in related}
    vids = sorted((v for v in db.videos() if v.get('privacy') == 'public' and v['id'] not in linked),
                  key=lambda v: v.get('published') or '', reverse=True)
    recent = [{'label': v.get('title') or v['id'], 'url': f'https://youtu.be/{v["id"]}', 'kind': views.video_kind(v),
               'published': (v.get('published') or '')[:10]} for v in vids[:RECENT]]
    return {'fixed': (db.settings().get('description_links') or '').strip(), 'related': related, 'recent': recent}


def prompt_block(c: dict) -> str:
    """What the agent sees: the only links it may put in a description."""
    lines = ['LINKS: use only these real links, never invent a URL and never write a placeholder such as '
             '"[LINK: ...]" (published as-is); when no link fits, leave that line out.']
    if c['fixed']:
        lines += ['- End the description (just before the hashtags) with this block, exactly as written:', c['fixed']]
    if c['related']:
        lines += ["- This video's other posts (link them where they fit):"] + [f'  {x["label"]} - {x["url"]}' for x in c['related']]
    if c['recent']:
        lines += ['- Recent videos on the channel (link 1-3 that a viewer of this one would watch next, e.g. the previous round):']
        lines += [f'  [{x["kind"]}, {x["published"]}] {x["label"]} - {x["url"]}' for x in c['recent']]
    return '\n'.join(lines)

