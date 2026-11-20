#!/usr/bin/env python3
"""Tokens spent per edited video, read from the agents' local session logs (nothing leaves the machine).

  python3 tools/tokens.py log work/<proj> --name <video>    # render.py runs this: upsert a row in logs/token_usage.csv
  python3 tools/tokens.py report                            # the log as a table, with totals
  python3 tools/tokens.py log work/<proj> --name <video> --since 2026-11-19T10:56 --until 2026-11-19T11:58 --note ".."

Counts every model call in sessions that mention work/<proj>, from the user prompt that started the project (the
last prompt before the work/<proj> folder was created, or --since) until now (or --until). Sources: GitHub Copilot
(CLI and VS Code agent: ~/.copilot/session-state/*/events.jsonl) and Claude Code (~/.claude/projects/**/*.jsonl).
input = all prompt tokens incl. cache reads/writes, cached = cache reads (cheap, but still tokens), total = in + out.
"""
import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / 'logs' / 'token_usage.csv'
FIELDS = ['date', 'video', 'project', 'agents', 'models', 'calls', 'input_tokens', 'cached_tokens', 'output_tokens',
          'total_tokens', 'note']
HOME = Path.home()


def ts(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00'))


def when(s):
    d = datetime.fromisoformat(s)
    return (d if d.tzinfo else d.astimezone()).astimezone(timezone.utc)


def copilot_events(path):
    """-> (user prompt times, [(time, model, input, cached, output)])"""
    prompts, calls = [], []
    for line in path.open(errors='ignore'):
        if '"user.message"' not in line and '"session.usage_record"' not in line:
            continue
        e = json.loads(line)
        if e.get('type') == 'user.message':
            prompts.append(ts(e['timestamp']))
        elif e.get('type') == 'session.usage_record':
            u = e['data']['usage']
            calls.append((ts(e['timestamp']), u.get('model', '?'), u.get('inputTokens') or 0,
                          u.get('cacheReadTokens') or 0, u.get('outputTokens') or 0))
    return prompts, calls


def claude_events(path):
    prompts, msgs = [], {}
    for line in path.open(errors='ignore'):
        if '"usage"' not in line and '"type":"user"' not in line.replace(' ', ''):
            continue
        e = json.loads(line)
        m = e.get('message') or {}
        if e.get('type') == 'user' and not e.get('isSidechain'):
            content = m.get('content')
            if isinstance(content, str) or any(c.get('type') == 'text' for c in content or [] if isinstance(c, dict)):
                prompts.append(ts(e['timestamp']))
        elif e.get('type') == 'assistant' and m.get('usage') and m.get('model') != '<synthetic>':
            u = m['usage']
            inp = sum(u.get(k) or 0 for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
            # one API response is logged once per content block: keep the last (final) usage per message id
            msgs[m.get('id') or e.get('uuid')] = (ts(e['timestamp']), m.get('model', '?'), inp,
                                                  u.get('cache_read_input_tokens') or 0, u.get('output_tokens') or 0)
    return prompts, list(msgs.values())


def sources(since):
    copilot = Path(os.environ.get('COPILOT_HOME', HOME / '.copilot')) / 'session-state'
    for p in copilot.glob('*/events.jsonl'):
        yield 'copilot', p, copilot_events
    for p in (HOME / '.claude' / 'projects').rglob('*.jsonl'):
        yield 'claude-code', p, claude_events


def measure(proj, since, until, exact):
    mention = re.compile(rf'work/{re.escape(proj.name)}(?![\w-])')
    agents, models, tot = set(), set(), [0, 0, 0, 0]
    for agent, path, parse in sources(since):
        try:
            if path.stat().st_mtime < since.timestamp() or not mention.search(path.read_text(errors='ignore')):
                continue
            prompts, calls = parse(path)
        except (OSError, ValueError, KeyError):
            continue
        start = since if exact else max((t for t in prompts if t <= since), default=since)
        hits = [c for c in calls if start <= c[0] <= until]
        if hits:
            agents.add(agent)
            models.update(c[1] for c in hits)
        for c in hits:
            tot[0] += 1
            tot[1] += c[2]
            tot[2] += c[3]
            tot[3] += c[4]
    return agents, models, tot


def human(n):
    n = int(n or 0)
    return f'{n / 1e6:.2f}M' if n >= 1e6 else f'{n / 1e3:.1f}k' if n >= 1e3 else str(n)


def read_log():
    if not LOG.exists():
        return []
    with LOG.open() as f:
        return list(csv.DictReader(f))


def log(a):
    proj = Path(a.proj).resolve()
    if not proj.is_dir():
        sys.exit(f'no project folder {a.proj}')
    st = proj.stat()
    since = when(a.since) if a.since else datetime.fromtimestamp(getattr(st, 'st_birthtime', st.st_ctime), timezone.utc)
    until = when(a.until) if a.until else datetime.now(timezone.utc)
    agents, models, (calls, inp, cached, out) = measure(proj, since, until, exact=bool(a.since))
    row = {'date': until.astimezone().strftime('%Y-%m-%d'), 'video': a.name or proj.name, 'project': proj.name,
           'agents': ' + '.join(sorted(agents)), 'models': ' + '.join(sorted(models)), 'calls': calls,
           'input_tokens': inp, 'cached_tokens': cached, 'output_tokens': out, 'total_tokens': inp + out,
           'note': a.note or ('' if calls else 'no local session logs found (agent without token logs?)')}
    rows = [r for r in read_log() if (r['project'], r['video']) != (row['project'], row['video'])] + [row]
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open('w', newline='') as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r['date'], r['video'])))
    print(f'tokens for {row["video"]}: {human(inp)} in ({human(cached)} cached) + {human(out)} out = '
          f'{human(inp + out)} total, {calls} calls [{row["agents"] or "-"}] -> {LOG.relative_to(ROOT)}')


def report(_):
    rows = read_log()
    if not rows:
        sys.exit('no logs/token_usage.csv yet - it is written by tools/render.py')
    print(f'{"date":<11}{"video":<28}{"calls":>6}{"input":>9}{"cached":>9}{"output":>9}{"total":>9}  agents')
    for r in rows:
        print(f'{r["date"]:<11}{r["video"][:27]:<28}{r["calls"]:>6}{human(r["input_tokens"]):>9}'
              f'{human(r["cached_tokens"]):>9}{human(r["output_tokens"]):>9}{human(r["total_tokens"]):>9}  {r["agents"]}')
    total = sum(int(r['total_tokens'] or 0) for r in rows)
    print(f'{len(rows)} videos, {human(total)} tokens total, {human(total / len(rows))} per video')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    lg = sub.add_parser('log')
    lg.add_argument('proj')
    lg.add_argument('--name', help='video name (output/<name>.mp4); default: project name')
    lg.add_argument('--since', help='ISO time; default: last prompt before work/<proj> was created')
    lg.add_argument('--until', help='ISO time; default: now')
    lg.add_argument('--note', default='')
    sub.add_parser('report')
    a = ap.parse_args()
    (log if a.cmd == 'log' else report)(a)


if __name__ == '__main__':
    main()
