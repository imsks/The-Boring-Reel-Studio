#!/usr/bin/env python3
"""Tokens and dollars spent per edited video, read from the agents' local session logs (nothing leaves the machine).

  python3 tools/tokens.py log work/<proj> --name <video>    # render.py runs this: upsert a row in logs/token_usage.csv
  python3 tools/tokens.py report [--video <name>] [--refresh]   # the log with $ and totals; one video's steps
  python3 tools/tokens.py estimate <video.mp4> | --seconds 60 [--model M ...]   # tokens/$/context a new edit needs
  python3 tools/tokens.py log work/<proj> --name <video> --since 2026-11-19T10:56 --until 2026-11-19T11:58 --note ".."

Counts every model call in sessions that mention work/<proj>, from the user prompt that started the project (the
last prompt before the work/<proj> folder was created, or --since) until now (or --until). Sources: GitHub Copilot
(CLI and VS Code agent: ~/.copilot/session-state/*/events.jsonl) and Claude Code (~/.claude/projects/**/*.jsonl).
input = all prompt tokens incl. cache reads/writes, cached = cache reads (cheap, but still tokens), total = in + out.
$ = what Copilot billed for each call (AI credits, $0.01 each, logged per call) or else today's list price from
tools/prices.py. log also writes logs/runs/<video>.json: tokens and $ per model and per pipeline step.
"""
import argparse
import csv
import json
import os
import re
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prices  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / 'logs' / 'token_usage.csv'
RUNS = ROOT / 'logs' / 'runs'
FIELDS = ['date', 'video', 'project', 'agents', 'models', 'calls', 'input_tokens', 'cached_tokens',
          'cache_write_tokens', 'output_tokens', 'reasoning_tokens', 'total_tokens', 'peak_context', 'video_seconds',
          'cost_usd', 'cost_source', 'note']
PHASES = ['setup', 'prepare', 'transcribe', 'plan', 'storyboard', 'iterate', 'render', 'qa']
STEPS = [('prepare', 'tools/prepare.py'), ('prepare', 'tools/voiceover.py'), ('transcribe', 'tools/transcribe.py'),
         ('transcribe', 'tools/align_vo.py'), ('storyboard', 'tools/storyboard.py'), ('render', 'tools/render.py')]
SHELLS = {'bash', 'shell', 'powershell', 'run_in_terminal'}
APPROVE = re.compile(r'\s*(yes|yep|ok|okay|go|approved?|render( it)?|looks good|lgtm)\b', re.I)
HOME = Path.home()


def ts(s):
    return datetime.fromisoformat(s.replace('Z', '+00:00'))


def when(s):
    d = datetime.fromisoformat(s)
    return (d if d.tzinfo else d.astimezone()).astimezone(timezone.utc)


def copilot_usd(details):
    """Copilot's billed $ for one call: token counts x nano-AI-credit rates (1 credit = $0.01)."""
    return sum(d['tokenCount'] * d['costPerBatch'] / d['batchSize'] for d in details) / 1e11


def call(t, model, inp, cached, written, out, reasoning=0, ms=None, limit=None, usd=None, n=1):
    return {'t': t, 'model': model or '?', 'input': inp or 0, 'cached': cached or 0, 'written': written or 0,
            'output': out or 0, 'reasoning': reasoning or 0, 'ms': ms, 'limit': limit, 'usd': usd,
            'src': None if usd is None else 'copilot', 'n': n}


def tool_summary(args):
    if not isinstance(args, dict):
        return str(args or '')
    for k in ('command', 'path', 'file_path', 'pattern', 'url', 'query', 'skill', 'description'):
        if args.get(k):
            return str(args[k])
    return json.dumps(args, ensure_ascii=False)[:300]


def tool(t, name, args):
    return {'t': t, 'end': None, 'name': name or '?', 'args': args or {}, 'cmd': tool_summary(args), 'ok': None,
            'error': None, 'result': ''}


def copilot_events(path):
    """-> (prompts [(time, text)], calls [dict], tools [dict]) of one Copilot session log."""
    prompts, calls, tools, shutdown = [], [], {}, None
    for line in path.open(errors='ignore'):
        if not any(k in line for k in ('"user.message"', '"session.usage_record"', '"tool.execution_',
                                       '"session.shutdown"')):
            continue
        e = json.loads(line)
        typ, d, t = e.get('type'), e.get('data') or {}, ts(e['timestamp'])
        if typ == 'user.message':
            prompts.append((t, d.get('content') or ''))
        elif typ == 'session.usage_record':
            u = d['usage']
            details = (u.get('copilotUsage') or {}).get('tokenDetails')
            calls.append(call(t, u.get('model'), u.get('inputTokens'), u.get('cacheReadTokens'),
                              u.get('cacheWriteTokens'), u.get('outputTokens'), u.get('reasoningTokens'),
                              u.get('duration'), u.get('maxPromptTokens'), copilot_usd(details) if details else None))
        elif typ == 'tool.execution_start':
            tools[d.get('toolCallId')] = tool(t, d.get('toolName'), d.get('arguments'))
        elif typ == 'tool.execution_complete' and d.get('toolCallId') in tools:
            tools[d['toolCallId']].update(end=t, ok=d.get('success'), error=(d.get('error') or {}).get('message'),
                                          result=str((d.get('result') or {}).get('content') or ''))
        elif typ == 'session.shutdown':
            shutdown = (t, d)
    if not calls and shutdown:  # older CLIs log no per-call usage: one row per model from the session totals
        t, d = shutdown
        for model, mm in (d.get('modelMetrics') or {}).items():
            u, aiu = mm.get('usage') or {}, mm.get('totalNanoAiu')
            calls.append({**call(t, model, u.get('inputTokens'), u.get('cacheReadTokens'), u.get('cacheWriteTokens'),
                                 u.get('outputTokens'), u.get('reasoningTokens'),
                                 usd=None if aiu is None else aiu / 1e11, n=(mm.get('requests') or {}).get('count') or 1),
                          'aggregate': True})
    return prompts, calls, list(tools.values())


def claude_events(path):
    prompts, msgs, tools = [], {}, {}
    for line in path.open(errors='ignore'):
        if '"usage"' not in line and '"type":"user"' not in line.replace(' ', ''):
            continue
        e = json.loads(line)
        m, t = e.get('message') or {}, ts(e['timestamp'])
        content = m.get('content')
        blocks = [c for c in content if isinstance(c, dict)] if isinstance(content, list) else []
        if e.get('type') == 'user' and not e.get('isSidechain'):
            if isinstance(content, str) or any(c.get('type') == 'text' for c in blocks):
                prompts.append((t, content if isinstance(content, str) else
                                ' '.join(c.get('text', '') for c in blocks if c.get('type') == 'text')))
            for c in blocks:
                if c.get('type') == 'tool_result' and c.get('tool_use_id') in tools:
                    res = c.get('content')
                    res = res if isinstance(res, str) else json.dumps(res, ensure_ascii=False)
                    tools[c['tool_use_id']].update(end=t, ok=not c.get('is_error'), result=res,
                                                   error=res[:300] if c.get('is_error') else None)
        elif e.get('type') == 'assistant' and m.get('usage') and m.get('model') != '<synthetic>':
            u = m['usage']
            inp = sum(u.get(k) or 0 for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
            # one API response is logged once per content block: keep the last (final) usage per message id
            msgs[m.get('id') or e.get('uuid')] = call(t, m.get('model'), inp, u.get('cache_read_input_tokens'),
                                                      u.get('cache_creation_input_tokens'), u.get('output_tokens'),
                                                      (u.get('output_tokens_details') or {}).get('thinking_tokens'))
            for c in blocks:
                if c.get('type') == 'tool_use':
                    tools[c.get('id')] = tool(t, c.get('name'), c.get('input'))
    return prompts, list(msgs.values()), list(tools.values())


def sources():
    copilot = Path(os.environ.get('COPILOT_HOME', HOME / '.copilot')) / 'session-state'
    for p in copilot.glob('*/events.jsonl'):
        yield 'copilot', p, copilot_events
    for p in (HOME / '.claude' / 'projects').rglob('*.jsonl'):
        yield 'claude-code', p, claude_events


def price_missing(calls, agent):
    """List-price $ (tools/prices.py) for calls the agent's log didn't bill."""
    for c in calls:
        if c['usd'] is None:
            entry = prices.lookup(c['model'], agent)
            c['usd'] = prices.cost(prices.rates(entry, c['t'], c['input'] // max(1, c['n'])), c['input'], c['cached'],
                                   c['written'], c['output'])
            c['src'] = None if c['usd'] is None else 'list'
    return calls


def phases(prompts, tools, calls):
    """Tag each call with the pipeline step it served: setup prepare transcribe plan storyboard iterate render qa."""
    marks = []
    for x in tools:
        if x['name'].lower() not in SHELLS:
            continue
        step = next((s for s, script in STEPS if script in x['cmd']), None)
        if not step or (step == 'render' and ('--frames' in x['cmd'] or '--audio-only' in x['cmd'])):
            continue
        marks.append((x['t'], step))
        if step in ('transcribe', 'render') and x['end']:
            marks.append((x['end'], 'plan' if step == 'transcribe' else 'qa'))
    boards = sorted(t for t, s in marks if s == 'storyboard')
    marks += [(t, 'render' if APPROVE.match(text) else 'iterate') for t, text in prompts if boards and t > boards[0]]
    marks.sort(key=lambda m: m[0])
    for c in calls:
        c['phase'] = 'n/a' if c.get('aggregate') else next((s for t, s in reversed(marks) if t <= c['t']), 'setup')
    return calls


def totals(calls):
    tot = {k: sum(c[k] for c in calls) for k in ('input', 'cached', 'written', 'output', 'reasoning')}
    billed = [c['usd'] for c in calls if c['usd'] is not None]
    prompts = [c['input'] for c in calls if not c.get('aggregate')]
    tot.update(calls=sum(c['n'] for c in calls), usd=sum(billed) if billed else None,
               unpriced=len(calls) - len(billed), peak=max(prompts) if prompts else None,
               median=int(statistics.median(prompts)) if prompts else None,
               limit=max((c['limit'] for c in calls if c.get('limit')), default=None),
               src='+'.join(sorted({c['src'] for c in calls if c['src']})))
    return tot


def breakdown(calls, key):
    groups = {}
    for c in calls:
        groups.setdefault(c[key], []).append(c)
    order = PHASES + ['n/a'] if key == 'phase' else sorted(groups)
    return {k: totals(groups[k]) for k in order if k in groups}


def measure(proj, since, until, exact):
    """-> (agents, calls tagged with a phase) of the sessions that mention work/<proj> within the window."""
    mention = re.compile(rf'work/{re.escape(proj.name)}(?![\w-])')
    agents, calls, tools, prompts = set(), [], [], []
    for agent, path, parse in sources():
        try:
            if path.stat().st_mtime < since.timestamp() or not mention.search(path.read_text(errors='ignore')):
                continue
            p, c, t = parse(path)
        except (OSError, ValueError, KeyError):
            continue
        start = since if exact else max((t0 for t0, _ in p if t0 <= since), default=since)
        hits = [x for x in c if start <= x['t'] <= until]
        if hits:
            agents.add(agent)
            calls += price_missing(hits, agent)
            tools += [x for x in t if start <= x['t'] <= until]
            prompts += [x for x in p if start <= x[0] <= until]
    return agents, phases(prompts, tools, calls)


def human(n):
    n = int(n or 0)
    return f'{n / 1e6:.2f}M' if n >= 1e6 else f'{n / 1e3:.1f}k' if n >= 1e3 else str(n)


def dollars(usd, approx=False):
    return '-' if usd is None else f'{"≈" if approx else ""}${usd:.2f}'


def read_log():
    if not LOG.exists():
        return []
    with LOG.open() as f:
        return list(csv.DictReader(f))


def video_seconds(proj):
    for name in ('edit.json', 'meta.json'):
        if (proj / name).exists():
            d = json.loads((proj / name).read_text()).get('duration')
            if d:
                return round(float(d), 1)
    return None


def log(a):
    proj = Path(a.proj).resolve()
    if not proj.is_dir():
        sys.exit(f'no project folder {a.proj}')
    st = proj.stat()
    since = when(a.since) if a.since else datetime.fromtimestamp(getattr(st, 'st_birthtime', st.st_ctime), timezone.utc)
    until = when(a.until) if a.until else datetime.now(timezone.utc)
    agents, calls = measure(proj, since, until, exact=bool(a.since))
    tot, name = totals(calls), a.name or proj.name
    row = {'date': until.astimezone().strftime('%Y-%m-%d'), 'video': name, 'project': proj.name,
           'agents': ' + '.join(sorted(agents)), 'models': ' + '.join(sorted({c['model'] for c in calls})),
           'calls': tot['calls'], 'input_tokens': tot['input'], 'cached_tokens': tot['cached'],
           'cache_write_tokens': tot['written'], 'output_tokens': tot['output'], 'reasoning_tokens': tot['reasoning'],
           'total_tokens': tot['input'] + tot['output'], 'peak_context': tot['peak'] or '',
           'video_seconds': video_seconds(proj) or '', 'cost_usd': '' if tot['usd'] is None else f'{tot["usd"]:.3f}',
           'cost_source': tot['src'] + (' partial' if tot['usd'] is not None and tot['unpriced'] else ''),
           'note': a.note or ('' if calls else 'no local session logs found (agent without token logs?)')}
    rows = [r for r in read_log() if (r['project'], r['video']) != (row['project'], row['video'])] + [row]
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open('w', newline='') as f:
        w = csv.DictWriter(f, FIELDS, restval='', extrasaction='ignore')
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r['date'], r['video'])))
    if calls:
        RUNS.mkdir(parents=True, exist_ok=True)
        (RUNS / f'{name}.json').write_text(json.dumps(
            {'video': name, 'project': proj.name, 'seconds': row['video_seconds'] or None, 'totals': tot,
             'models': breakdown(calls, 'model'), 'phases': breakdown(calls, 'phase'), 'prices': prices.info()}, indent=1))
    print(f'tokens for {name}: {human(tot["input"])} in ({human(tot["cached"])} cached) + {human(tot["output"])} out = '
          f'{human(tot["input"] + tot["output"])} total, {tot["calls"]} calls, {dollars(tot["usd"])} '
          f'[{row["agents"] or "-"}] -> {LOG.relative_to(ROOT)}')


def row_cost(r):
    """-> (usd, approximate?): rows logged before costs existed are priced at today's list price."""
    if r.get('cost_usd'):
        return float(r['cost_usd']), False
    models = [m for m in (r.get('models') or '').split(' + ') if m]
    if len(models) != 1:
        return None, False
    inp, n = int(r['input_tokens'] or 0), int(r['calls'] or 0) or 1
    entry = prices.lookup(models[0], (r.get('agents') or '').split(' + ')[0])
    usd = prices.cost(prices.rates(entry, datetime.fromisoformat(r['date']), inp // n), inp, int(r['cached_tokens'] or 0),
                      int(r.get('cache_write_tokens') or 0), int(r['output_tokens'] or 0))
    return usd, usd is not None


def row_seconds(r):
    return float(r.get('video_seconds') or 0) or video_seconds(ROOT / 'work' / r['project'])


def report(a):
    if a.refresh:
        prices.feed('genai-prices', refresh=True)
    if a.video:
        return report_video(a.video)
    rows = read_log()
    if not rows:
        sys.exit('no logs/token_usage.csv yet - it is written by tools/render.py')
    print(f'{"date":<11}{"video":<28}{"sec":>5}{"calls":>6}{"input":>8}{"cached":>8}{"output":>8}{"total":>8}'
          f'{"peak":>7}{"$":>9}{"$/min":>8}  agents / models')
    spent, approx = 0.0, False
    for r in rows:
        usd, est = row_cost(r)
        secs = row_seconds(r)
        spent, approx = spent + (usd or 0), approx or est
        per_min = dollars(usd * 60 / secs, est) if usd is not None and secs else '-'
        print(f'{r["date"]:<11}{r["video"][:27]:<28}{(f"{secs:.0f}" if secs else "-"):>5}{r["calls"]:>6}'
              f'{human(r["input_tokens"]):>8}{human(r["cached_tokens"]):>8}{human(r["output_tokens"]):>8}'
              f'{human(r["total_tokens"]):>8}{(human(r.get("peak_context")) if r.get("peak_context") else "-"):>7}'
              f'{dollars(usd, est):>9}{per_min:>8}  {r["agents"]} {r["models"]}')
    total = sum(int(r['total_tokens'] or 0) for r in rows)
    print(f'{len(rows)} videos, {human(total)} tokens and {dollars(spent, approx)} total, '
          f'{human(total / len(rows))} and {dollars(spent / len(rows), approx)} per video')
    print(f'$ = Copilot-billed AI credits where logged{", ≈ = today list price" if approx else ""} | '
          f'prices: {prices.info()} | per step: tokens.py report --video <name>')


def report_video(name):
    path = RUNS / f'{name}.json'
    if not path.exists():
        sys.exit(f'no {path.relative_to(ROOT)} - it is written when tokens.py logs the video (render.py does)')
    run = json.loads(path.read_text())
    tot = run['totals']
    print(f'{name}: {human(tot["input"] + tot["output"])} tokens, {tot["calls"]} calls, {dollars(tot["usd"])}, '
          f'peak context {human(tot["peak"]) if tot.get("peak") else "-"}')
    for title, part in (('step', run['phases']), ('model', run['models'])):
        print(f'\n{title:<22}{"calls":>6}{"input":>9}{"cached":>9}{"output":>9}{"$":>9}{"share":>7}')
        for k, t in part.items():
            share = f'{100 * t["usd"] / tot["usd"]:.0f}%' if t.get('usd') is not None and tot.get('usd') else '-'
            print(f'{k:<22}{t["calls"]:>6}{human(t["input"]):>9}{human(t["cached"]):>9}{human(t["output"]):>9}'
                  f'{dollars(t["usd"]):>9}{share:>7}')


def history():
    """Finished edits (token log rows not marked outlier + complete eval runs) as per-run token totals."""
    out = []
    for r in read_log():
        models = [m for m in (r.get('models') or '').split(' + ') if m]
        secs = row_seconds(r)
        if (r.get('note') or '').startswith('outlier') or len(models) != 1 or not secs or not int(r['calls'] or 0):
            continue
        out.append({'model': models[0], 'agent': (r.get('agents') or 'copilot').split(' + ')[0], 'seconds': secs,
                    'calls': int(r['calls']), 'input': int(r['input_tokens'] or 0), 'cached': int(r['cached_tokens'] or 0),
                    'written': int(r.get('cache_write_tokens') or 0), 'output': int(r['output_tokens'] or 0),
                    'peak': int(r.get('peak_context') or 0) or None, 'limit': None,
                    'phases': (json.loads((RUNS / f'{r["video"]}.json').read_text())['phases']
                               if (RUNS / f'{r["video"]}.json').exists() else {})})
    for p in sorted((ROOT / 'evals' / 'runs').glob('*/run.json')):
        run = json.loads(p.read_text())
        t = run.get('totals') or {}
        if run.get('status') == 'complete' and run.get('seconds') and t.get('calls'):
            out.append({'model': run['model'], 'agent': 'copilot', 'seconds': run['seconds'], 'calls': t['calls'],
                        **{k: t[k] for k in ('input', 'cached', 'written', 'output')}, 'peak': t.get('peak'),
                        'limit': t.get('limit'), 'phases': run.get('phases') or {}})
    return out


def probe_seconds(video):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', video],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def spread(values, fmt):
    values = sorted(values)
    mid = fmt(statistics.median(values))
    return mid if len(values) == 1 else f'{mid} ({fmt(values[0])}-{fmt(values[-1])})'


def forecast(model, secs, hist):
    """-> (tokens, usd, own runs, price entry) for a `secs` video on `model`, scaled by length from finished edits."""
    own = [h for h in hist if h['model'] == model]
    entry = prices.lookup(model, 'copilot')
    toks, usd = [], []
    for h in own or hist:
        k = secs / h['seconds']
        inp, cached, written, out = (int(h[f] * k) for f in ('input', 'cached', 'written', 'output'))
        toks.append(inp + out)
        c = prices.cost(prices.rates(entry, None, h['input'] // max(1, h['calls'])), inp, cached, written, out)
        if c is not None:
            usd.append(c)
    return toks, usd, own, entry


def estimate(a):
    if not (a.seconds or a.video):
        sys.exit('give a video file or --seconds N')
    secs = a.seconds or probe_seconds(a.video)
    hist = history()
    if not hist:
        sys.exit('no finished edits logged yet (logs/token_usage.csv or evals/runs) - nothing to forecast from')
    peak = max((h['peak'] or 0) for h in hist)
    need = int(peak * 1.15) if peak else None
    print(f'A {secs:.0f} s video, scaled from {len(hist)} finished edit(s) by length; $ at list price today:')
    print(f'{"model":<22}{"runs":>5}  {"tokens":<24}{"$":<22}{"context need / window":<24}')
    for m in a.model or sorted({h['model'] for h in hist}):
        toks, usd, own, entry = forecast(m, secs, hist)
        window = max((h['limit'] or 0 for h in own), default=0) or (entry or {}).get('context')
        fits = '' if not (need and window) else ' ok' if window >= need else ' TOO SMALL'
        ctx = f'{human(need) if need else "?"} / {human(window) if window else "?"}{fits}'
        runs = str(len(own)) if own else '0*'
        print(f'{m:<22}{runs:>5}  {spread(toks, human):<24}{(spread(usd, dollars) if usd else "- (no price)"):<22}{ctx:<24}')
    split = {}
    for h in hist:
        for p, t in (h['phases'] or {}).items():
            split[p] = split.get(p, 0) + t['input'] + t['output']
    if split:
        tot = sum(split.values())
        print('where tokens go: ' + ' · '.join(f'{p} {100 * v / tot:.0f}%' for p, v in split.items() if v))
    print('0* = no runs of this model yet: tokens from the other models, priced at its rates. Context need = largest '
          f'prompt seen x 1.15. prices: {prices.info()}')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    lg = sub.add_parser('log')
    lg.add_argument('proj')
    lg.add_argument('--name', help='video name (output/<name>.mp4); default: project name')
    lg.add_argument('--since', help='ISO time; default: last prompt before work/<proj> was created')
    lg.add_argument('--until', help='ISO time; default: now')
    lg.add_argument('--note', default='')
    rp = sub.add_parser('report')
    rp.add_argument('--video', help='per-step and per-model breakdown of one logged video')
    rp.add_argument('--refresh', action='store_true', help='download the price feed now')
    es = sub.add_parser('estimate')
    es.add_argument('video', nargs='?', help='the raw video to edit (its length is read with ffprobe)')
    es.add_argument('--seconds', type=float)
    es.add_argument('--model', action='append', help='model to price (repeatable); default: models in the history')
    a = ap.parse_args()
    {'log': log, 'report': report, 'estimate': estimate}[a.cmd](a)


if __name__ == '__main__':
    main()
