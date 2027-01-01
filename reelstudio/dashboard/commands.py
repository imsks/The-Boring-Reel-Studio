"""The dashboard's CLI commands (`reel dashboard`, `reel items`, `reel publish`, `reel thumbnail`); cli.py only parses."""
from __future__ import annotations

import time

from ..studio import ReelError
from . import checks, service
from .db import DB, PLATFORMS, import_projects


def dashboard(a) -> int:
    if a.install:
        print(service.install(a.port))
    elif a.uninstall:
        print(service.uninstall())
    elif a.status:
        print(service.status())
    else:
        from .server import serve

        serve(a.port, open_browser=not a.no_open, run_scheduler=not a.no_scheduler)
    return 0


def _targets_line(it: dict) -> str:
    return ' · '.join(f'{t["platform"]}{"(" + t["account"] + ")" if t["account"] else ""}: {t["status"]}' for t in it['targets'])


def items(a) -> int:
    db = DB()
    sub = a.items_cmd
    if sub == 'list':
        rows = db.items()
        for it in rows:
            print(f'{it["id"]:>4}  {it["title"]}  [{_targets_line(it) or "no platforms"}]' +
                  (f'  {it["project"]}' if it['project'] else ''))
        if not rows:
            print('no items yet: reel items add "<title>" or reel items import')
    elif sub == 'add':
        platforms = a.platform or ['youtube_long']
        targets = [{'platform': p, 'account': a.account if p == 'instagram_reel' else ''} for p in platforms]
        iid = db.add_item(a.title, idea=a.idea, pillar=a.pillar, project=a.project, targets=targets)
        print(f'item {iid}: {a.title} [{_targets_line(db.item(iid))}]')
    elif sub == 'import':
        created = import_projects(db)
        for iid in created:
            it = db.item(iid)
            print(f'item {iid}: {it["title"]} <- {it["project"]} [{_targets_line(it)}]')
        print(f'{len(created)} project(s) imported')
    elif sub == 'check':
        it = db.item(a.item)
        targets = [db.find_target(a.item, a.platform)] if a.platform else it['targets']
        if not targets:
            raise ReelError(f'item {a.item} has no platforms yet')
        failed = 0
        for t in targets:
            cs = checks.target_checks(db, t['id'])
            failed += len(checks.blocking(cs))
            print(f'{it["title"]} - {PLATFORMS[t["platform"]]}' + (f' ({t["account"]})' if t['account'] else ''))
            print(checks.format_checks(cs))
        print('ready to publish' if not failed else f'{failed} required check(s) failing - publishing is blocked')
        return 1 if failed else 0
    return 0


def publish(a) -> int:
    db = DB()
    t = db.find_target(a.item, a.platform)
    if a.platform == 'instagram_reel':
        if not a.url:
            raise ReelError('Instagram has no API here: pass --url <post URL> to mark it as published')
        if not a.yes:
            raise ReelError('add --yes to confirm')
        when = time.mktime(time.strptime(a.date, '%Y-%m-%d')) if a.date else None
        t = db.mark_published(t['id'], a.url, when)
        print(f'marked as published: {t["url"]} (post-publish tasks at 24 h / 48 h / 7 d added)')
        return 0
    from . import youtube

    if not youtube.connected():
        raise ReelError('YouTube is not connected: reel dashboard -> Settings -> YouTube')
    t = youtube.publish(db, youtube.client_for(db), t['id'], confirm=a.yes, schedule=a.schedule, privacy=a.privacy)
    print(f'status: {t["status"]}')
    return 0


def thumbnail(a) -> int:
    from .thumbnails import make_thumbnail

    db = DB()
    th = make_thumbnail(db, a.item, at=a.at, text=a.text, stamp=a.stamp, side=a.side)
    if a.choose:
        db.choose_thumbnail(th['id'])
    print(f'thumbnail {th["id"]}: {th["path"]} ({th["width"]}x{th["height"]}, {th["bytes"] / 1e6:.2f} MB)'
          + (' - chosen' if a.choose else ' - choose it on the item page or with --choose'))
    return 0
