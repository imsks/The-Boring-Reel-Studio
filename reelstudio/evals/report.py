"""Leaderboard and full run logs for the reel-editing evals (written by `reel eval report` and `collect`).

  evals/README.md        leaderboard, quality vs $ chart, where the tokens go, what an edit needs (renders on GitHub)
  evals/leaderboard.svg  quality vs $ per run on a log scale, Pareto line
  evals/report.html      the same plus every run: checks, judge, ratings, storyboards, the reel and its full event log
"""
import csv
import html
import json
import math
import re
import statistics
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from ..studio import EVALS
from ..tokens import PHASES, human

RUNS = EVALS / 'runs'
TICKS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100]
KINDS = ['user', 'assistant', 'call', 'tool', 'note']


def load(p):
    return json.loads(Path(p).read_text())


def esc(s):
    return html.escape('' if s is None else str(s))


def dollars(x):
    return '-' if x is None else f'${x:.2f}' if x >= 0.1 else f'${x:.3f}'


def num(x, digits=0):
    return '-' if x is None else f'{x:.{digits}f}'


def mmss(sec):
    return '-' if sec is None else f'{int(sec // 60)}:{int(sec % 60):02d}'


def mean(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def ratings():
    out = defaultdict(list)
    if (EVALS / 'ratings.csv').exists():
        with (EVALS / 'ratings.csv').open() as f:
            for r in csv.DictReader(f):
                out[r['run_id']].append(int(r['score']))
    return out


def gather(cfg):
    rated, w = ratings(), cfg['weights']
    runs = []
    for p in sorted(RUNS.glob('*/run.json')):
        run, d = load(p), p.parent
        if run.get('status') == 'started':
            continue
        sc = load(d / 'scores.json') if (d / 'scores.json').exists() else {}
        jd = load(d / 'judge.json') if (d / 'judge.json').exists() else {}
        rs = rated.get(run['run_id'], [])
        parts = {'auto': sc.get('auto'), 'judge': jd.get('score'), 'human': mean([(r - 1) * 25 for r in rs])}
        have = {k: v for k, v in parts.items() if v is not None}
        q = sum(v * w[k] for k, v in have.items()) / sum(w[k] for k in have) if have else None
        t = run.get('totals') or {}
        runs.append({**run, 'dir': d, 'sc': sc, 'jd': jd, 'rs': rs, 'parts': parts, 'partial': len(have) < 3, 'totals': t,
                     'quality': min(q, 30.0) if q is not None and sc.get('hard_fail') else q, 'usd': t.get('usd'),
                     'tokens': (t.get('input') or 0) + (t.get('output') or 0),
                     'clean': not sc.get('hard_fail') and not sc.get('contaminated')})
    return runs


def by_model(runs, cfg):
    groups = defaultdict(list)
    for r in runs:
        groups[r['model']].append(r)
    out = []
    for m, rs in groups.items():
        q = [r['quality'] for r in rs if r['quality'] is not None]
        usd = mean([r['usd'] for r in rs])
        stepped = [r for r in rs if any(p in (r.get('phases') or {}) for p in PHASES)]
        out.append({'model': m, 'runs': rs, 'n': len(rs), 'q': mean(q), 'qmin': min(q) if q else None,
                    'qmax': max(q) if q else None, 'usd': usd, 'tokens': mean([r['tokens'] for r in rs]),
                    'parts': {k: mean([r['parts'][k] for r in rs]) for k in ('auto', 'judge', 'human')},
                    'per_s': mean([r['tokens'] / r['seconds'] for r in rs if r.get('seconds')]),
                    'usd_per_s': mean([r['usd'] / r['seconds'] for r in rs if r.get('seconds') and r['usd'] is not None]),
                    'peak': max((r['totals'].get('peak') or 0 for r in rs), default=0) or None,
                    'limit': max((r['totals'].get('limit') or 0 for r in rs), default=0) or None,
                    'wall': mean([r.get('wall_s') for r in rs]), 'clean': all(r['clean'] for r in rs),
                    'value': mean(q) / usd if q and usd else None, 'partial': any(r['partial'] for r in rs),
                    'steps': {p: mean([(r['phases'].get(p) or {}).get('usd') or 0 for r in stepped]) for p in PHASES}
                    if stepped else None})
    for m in out:  # Pareto: no other model is at least as good for at most the money
        m['pareto'] = m['q'] is not None and m['usd'] is not None and not any(
            o is not m and o['q'] is not None and o['usd'] is not None and o['q'] >= m['q'] and o['usd'] <= m['usd']
            and (o['q'] > m['q'] or o['usd'] < m['usd']) for o in out)
    out.sort(key=lambda m: (-(m['q'] if m['q'] is not None else -1), m['usd'] if m['usd'] is not None else 1e9))
    clean = [m for m in out if m['clean'] and m['q'] is not None]
    value = max((m for m in clean if m['value'] and m['q'] >= cfg['best_value_min_quality']),
                key=lambda m: m['value'], default=None)
    return out, (clean[0] if clean else None), value


def svg(models):
    pts = [m for m in models if m['q'] is not None and m['usd']]
    w, h, left, right, top, bottom = 760, 420, 70, 40, 30, 60
    if not pts:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="80" font-family="Helvetica, Arial, '
                'sans-serif"><text x="20" y="45">No scored runs yet</text></svg>')
    lo, hi = math.log10(min(m['usd'] for m in pts)) - 0.15, math.log10(max(m['usd'] for m in pts)) + 0.15
    if hi - lo < 0.6:
        lo, hi = (lo + hi) / 2 - 0.3, (lo + hi) / 2 + 0.3
    x = lambda usd: left + (math.log10(usd) - lo) / (hi - lo) * (w - left - right)  # noqa: E731
    y = lambda q: top + (100 - q) / 100 * (h - top - bottom)  # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
           'font-family="Helvetica, Arial, sans-serif" font-size="12">', '<rect width="100%" height="100%" fill="#fff"/>']
    for q in range(0, 101, 20):
        out.append(f'<line x1="{left}" x2="{w - right}" y1="{y(q):.1f}" y2="{y(q):.1f}" stroke="#e5e5e5"/>'
                   f'<text x="{left - 8}" y="{y(q) + 4:.1f}" text-anchor="end" fill="#666">{q}</text>')
    for t in (t for t in TICKS if lo <= math.log10(t) <= hi):
        out.append(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{top}" y2="{h - bottom}" stroke="#e5e5e5"/>'
                   f'<text x="{x(t):.1f}" y="{h - bottom + 18}" text-anchor="middle" fill="#666">{dollars(t)}</text>')
    out.append(f'<text x="{(left + w - right) / 2}" y="{h - 14}" text-anchor="middle" fill="#333">$ per run (log scale)'
               f'</text><text transform="translate(18 {(top + h - bottom) / 2}) rotate(-90)" text-anchor="middle" '
               'fill="#333">quality (0-100)</text>')
    frontier = sorted((m for m in pts if m['pareto']), key=lambda m: m['usd'])
    if len(frontier) > 1:
        out.append('<polyline fill="none" stroke="#7a7" stroke-dasharray="5 4" stroke-width="2" points="'
                   + ' '.join(f'{x(m["usd"]):.1f},{y(m["q"]):.1f}' for m in frontier) + '"/>')
    for m in pts:
        color = '#2a8f4a' if m['clean'] else '#c0392b'
        out.append(f'<circle cx="{x(m["usd"]):.1f}" cy="{y(m["q"]):.1f}" r="6" fill="{color}"/>'
                   f'<text x="{x(m["usd"]) + 9:.1f}" y="{y(m["q"]) - 8:.1f}" fill="#222">{esc(m["model"])} '
                   f'({m["n"]})</text>')
    out.append('</svg>')
    return '\n'.join(out)


def flags(r):
    return ' '.join(f for f, on in (('HARD FAIL', r['sc'].get('hard_fail')), ('CONTAMINATED', r['sc'].get('contaminated')),
                                    ('partial', r['partial'])) if on)


def needs(m, secs):
    if not m['per_s']:
        return '-'
    usd = f', {dollars(m["usd_per_s"] * secs)}' if m['usd_per_s'] is not None else ''
    return f'{human(m["per_s"] * secs)}{usd}'


def readme(models, best, value, runs, cases, cfg, prices_info):
    out = ['# Model evals: reel editing', '',
           'Every model edits the same test clip in Copilot CLI with the same scripted replies (a change request, then '
           '"yes"); the run is then scored. Generated by `reel eval batch` / `reel eval report` - do not edit '
           'by hand. Full logs of every run: [report.html](report.html) (open it locally).', '']
    if best:
        out.append(f'**Best quality:** {best["model"]} ({best["q"]:.0f}/100, {dollars(best["usd"])} per run)'
                   + (f' · **Best value:** {value["model"]} ({value["q"]:.0f}/100 for {dollars(value["usd"])}, '
                      f'{value["value"]:.0f} points per $)' if value else ''))
        out.append('')
    out += ['![quality vs $ per run](leaderboard.svg)', '',
            '| # | model | runs | quality | auto · judge · human | $ per run | tokens per run | peak context / limit '
            '| time | points per $ | |', '|---|---|---|---|---|---|---|---|---|---|---|']
    for i, m in enumerate(models, 1):
        rng = f' ({m["qmin"]:.0f}-{m["qmax"]:.0f})' if m['n'] > 1 and m['qmin'] is not None else ''
        tags = ' '.join(t for t, on in (('Pareto', m['pareto']), ('flagged', not m['clean']), ('partial', m['partial']))
                        if on)
        out.append(f'| {i} | {m["model"]} | {m["n"]} | **{num(m["q"])}**{rng} | '
                   + ' · '.join(num(m['parts'][k]) for k in ('auto', 'judge', 'human'))
                   + f' | {dollars(m["usd"])} | {human(m["tokens"])} | '
                   f'{human(m["peak"]) if m["peak"] else "-"} / {human(m["limit"]) if m["limit"] else "-"} | '
                   f'{mmss(m["wall"])} | {num(m["value"])} | {tags} |')
    stepped = [m for m in models if m['steps']]
    out += ['', '## Where the money goes (average $ per run, by pipeline step)', '']
    if stepped:
        out += ['| model | ' + ' | '.join(PHASES) + ' |', '|---|' + '---|' * len(PHASES)]
        out += [f'| {m["model"]} | ' + ' | '.join(dollars(m['steps'][p]) if m['steps'][p] else '-' for p in PHASES)
                + ' |' for m in stepped]
    elif models:
        out.append('No per-call logs yet: Copilot CLI older than 1.0.103 only logs session totals (`copilot update`).')
    else:
        out.append('No runs yet: `reel eval batch <case> --models all` (or one model: `reel eval run <case> --model <model>`).')
    out += ['', '## What an edit needs (scaled by video length from these runs)', '',
            '| model | 30 s video | 60 s | 90 s | context needed |', '|---|---|---|---|---|']
    out += [f'| {m["model"]} | {needs(m, 30)} | {needs(m, 60)} | {needs(m, 90)} | '
            f'{human(m["peak"] * 1.15) if m["peak"] else "-"} |' for m in models]
    out += ['', '## Runs', '', '| run | model | status | quality | auto · judge · human | $ | tokens | calls | flags |',
            '|---|---|---|---|---|---|---|---|---|']
    for r in sorted(runs, key=lambda r: r['run_id']):
        out.append(f'| [{r["run_id"]}](report.html#{r["run_id"]}) | {r["model"]} | {r["status"]} | {num(r["quality"])} | '
                   + ' · '.join(num(r['parts'][k]) for k in ('auto', 'judge', 'human'))
                   + f' | {dollars(r["usd"])} | {human(r["tokens"])} | {r["totals"].get("calls", "-")} | {flags(r)} |')
    out += ['', '## Test cases', '']
    out += [f'- **{c["id"]}**: {c["title"]} ({c["end"] - c["start"]:.0f} s) · approved edit: '
            f'[sheet](cases/{c["id"]}/golden.jpg)' for c in cases]
    out += ['', '---',
            f'Quality = {cfg["weights"]["auto"]:.0%} automated checks + {cfg["weights"]["judge"]:.0%} LLM judge '
            f'({cfg["judge_model"]}) + {cfg["weights"]["human"]:.0%} blind human rating; parts that are missing are '
            'left out ("partial"). Rendering before "yes" caps a run at 30; runs that opened the approved edit are '
            'flagged and win no badge. $ = AI credits Copilot billed per call ($0.01 each), else list price. '
            f'Prices: {prices_info}. How it works: docs/TECHNICAL.md §13.', '']
    return '\n'.join(out)


CSS = """body{font:14px/1.45 -apple-system,Helvetica,Arial,sans-serif;margin:24px auto;max-width:1200px;color:#222;padding:0 16px}
table{border-collapse:collapse;margin:8px 0 16px;width:100%}th,td{border-bottom:1px solid #eee;padding:4px 6px;text-align:left;
vertical-align:top}th{background:#fafafa}td.n{text-align:right;white-space:nowrap}details.run{border:1px solid #ddd;
border-radius:8px;margin:12px 0;padding:8px 12px}details.run>summary{cursor:pointer;font-weight:600}.bad{color:#c0392b}
.ok{color:#2a8f4a}.muted{color:#888}pre{white-space:pre-wrap;margin:0;font:12px/1.4 Menlo,monospace}img{max-width:100%;
border:1px solid #ddd}.bar{display:inline-block;height:8px;background:#2a8f4a;vertical-align:middle}.grid{display:grid;
grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:4px 16px}tr.user td{background:#f3f7ff}tr.note td{background:#fff8e6}
.filters label{margin-right:12px}table.log{table-layout:fixed}table.log td{overflow-wrap:anywhere}table.log td.n{white-space:normal}
table.log code,table.log pre{white-space:pre-wrap;overflow-wrap:anywhere}"""

JS = """document.querySelectorAll('.filters input').forEach(function(cb){cb.addEventListener('change',function(){
var t=cb.closest('details');t.querySelectorAll('tr.'+cb.value).forEach(function(r){r.style.display=cb.checked?'':'none'})})});"""


def cost_curve(items):
    calls = [x for x in items if x['kind'] == 'call' and x.get('usd') is not None]
    if len(calls) < 2:
        return ''
    end, total, acc, pts = max(x['dt'] for x in calls) or 1, sum(x['usd'] for x in calls) or 1, 0.0, []
    for x in calls:
        acc += x['usd']
        pts.append(f'{10 + 580 * x["dt"] / end:.1f},{90 - 80 * acc / total:.1f}')
    return (f'<svg viewBox="0 0 600 100" width="600" height="100"><polyline fill="none" stroke="#2a8f4a" stroke-width="2" '
            f'points="{" ".join(pts)}"/><text x="12" y="14" font-size="11">cumulative $ (total {dollars(total)}) over '
            f'{mmss(end)}</text></svg>')


def log_rows(items):
    rows = []
    for x in items:
        k = x['kind']
        if k == 'call':
            what = f'{esc(x["model"])}' + (' (session total)' if x.get('aggregate') else '')
            toks = f'{human(x["in"])} in ({human(x["cached"])} cached, {human(x["written"])} written) / {human(x["out"])} out'
        elif k == 'tool':
            res = f'<details><summary>result</summary><pre>{esc(x.get("result"))}</pre></details>' if x.get('result') else ''
            err = f'<div class="bad">{esc(x["error"])}</div>' if x.get('error') else ''
            what, toks = f'<b>{esc(x["name"])}</b> <code>{esc(x["detail"])}</code>{err}{res}', ''
        else:
            text = x.get('text') or ''
            what = (f'<pre>{esc(text)}</pre>' if len(text) < 600 else
                    f'<details><summary>{esc(text[:160])}…</summary><pre>{esc(text)}</pre></details>')
            toks = ''
        ok = '' if k != 'tool' else '<span class="ok">ok</span>' if x.get('ok') else '<span class="bad">failed</span>' \
            if x.get('ok') is False else '?'
        rows.append(f'<tr class="{k}"><td class="n">{mmss(x["dt"])}</td><td>{esc(x.get("phase"))}</td><td>{k}</td>'
                    f'<td>{what}</td><td class="n">{toks}</td><td class="n">{dollars(x.get("usd")) if k == "call" else ""}'
                    f'</td><td class="n">{num((x.get("ms") or 0) / 1000, 1) + " s" if x.get("ms") else ""}</td>'
                    f'<td>{ok}</td></tr>')
    return rows


def run_section(r):
    d, rid, t = r['dir'], r['run_id'], r.get('totals') or {}
    items = [json.loads(ln) for ln in (d / 'log.jsonl').open()] if (d / 'log.jsonl').exists() else []
    facts = [('case', r['case']), ('model', f'{r["model"]} (used: {", ".join(r.get("models_used") or [])})'),
             ('effort', r.get('effort') or 'default'), ('status', r['status']), ('started', r.get('started_at')),
             ('wall time', mmss(r.get('wall_s'))), ('calls', t.get('calls')),
             ('tokens', f'{human(t.get("input"))} in · {human(t.get("cached"))} cached · {human(t.get("written"))} '
                        f'written · {human(t.get("output"))} out · {human(t.get("reasoning"))} reasoning'),
             ('cost', f'{dollars(t.get("usd"))} ({t.get("src") or "-"})'),
             ('peak context', f'{human(t.get("peak")) if t.get("peak") else "-"} of {human(t.get("limit")) if t.get("limit") else "-"}'),
             ('Copilot', f'{r.get("client")} {r.get("copilot_version")}'), ('session', r.get('session_id')),
             ('quality', f'{num(r["quality"])} = auto {num(r["parts"]["auto"])} · judge {num(r["parts"]["judge"])} · '
                         f'human {num(r["parts"]["human"])} {flags(r)}')]
    out = [f'<details class="run" id="{esc(rid)}"><summary>{esc(rid)} · {esc(r["model"])} · quality {num(r["quality"])} · '
           f'{dollars(r["usd"])} · {esc(r["status"])} {esc(flags(r))}</summary><div class="grid">']
    out += [f'<div><span class="muted">{esc(k)}</span><br>{esc(v)}</div>' for k, v in facts]
    out.append('</div>')
    for w in r.get('warnings') or []:
        out.append(f'<p class="bad">{esc(w)}</p>')
    phases = r.get('phases') or {}
    if phases:
        out.append('<h4>Per step</h4><table><tr><th>step</th><th>calls</th><th>input</th><th>cached</th><th>output</th>'
                   '<th>$</th></tr>' + ''.join(
                       f'<tr><td>{esc(p)}</td><td class="n">{v["calls"]}</td><td class="n">{human(v["input"])}</td>'
                       f'<td class="n">{human(v["cached"])}</td><td class="n">{human(v["output"])}</td>'
                       f'<td class="n">{dollars(v.get("usd"))}</td></tr>' for p, v in phases.items()) + '</table>')
    out.append(cost_curve(items))
    if r['sc'].get('checks'):
        out.append('<h4>Automated checks</h4><table><tr><th>group</th><th>check</th><th>score</th><th>detail</th></tr>')
        for c in r['sc']['checks']:
            s = c['score']
            bar = '<span class="muted">skipped</span>' if s is None else \
                f'<span class="bar" style="width:{60 * s:.0f}px"></span> {s:.2f}'
            out.append(f'<tr><td>{esc(c["group"])}</td><td>{esc(c["id"])}{" (hard)" if c.get("hard") else ""}</td>'
                       f'<td class="n">{bar}</td><td>{esc(c["detail"])}</td></tr>')
        out.append('</table>')
    if r['jd']:
        jd = r['jd']
        out.append(f'<h4>LLM judge: {esc(jd.get("model"))} · {num(jd.get("score"))}/100 · {dollars(jd.get("usd"))}'
                   f'{" · SELF-JUDGED" if jd.get("self_judged") else ""}</h4><p>{esc(jd.get("summary"))}</p><table>'
                   + ''.join(f'<tr><td>{esc(k)}</td><td class="n">{esc(v.get("score"))}/10</td><td>{esc(v.get("reason"))}'
                             f'</td></tr>' for k, v in (jd.get('criteria') or {}).items()) + '</table>')
    if r['rs']:
        out.append(f'<p>Human ratings (1-5): {", ".join(map(str, r["rs"]))}</p>')
    images = [(f'storyboard round {p.parent.name}', p) for p in
              sorted(d.glob('rounds/*/storyboard.jpg'), key=lambda p: int(p.parent.name))]
    images += [('final render', d / 'final_sheet.jpg')] if (d / 'final_sheet.jpg').exists() else []
    images.append(('approved edit (golden)', EVALS / 'cases' / r['case'] / 'golden.jpg'))
    for title, p in images:
        if p.exists():
            out.append(f'<h4>{esc(title)}</h4><img loading="lazy" src="{esc(p.relative_to(EVALS))}">')
    if (d / 'reel.mp4').exists():
        out.append(f'<h4>Reel</h4><video controls preload="none" width="270" src="{esc((d / "reel.mp4").relative_to(EVALS))}">'
                   '</video>')
    out.append('<h4>Full log</h4><div class="filters">' + ''.join(
        f'<label><input type="checkbox" value="{k}" checked> {k}</label>' for k in KINDS) + '</div>')
    out.append('<table class="log"><colgroup><col style="width:52px"><col style="width:78px"><col style="width:72px">'
               '<col><col style="width:210px"><col style="width:64px"><col style="width:56px"><col style="width:52px">'
               '</colgroup><tr><th>time</th><th>step</th><th>kind</th><th>what</th><th>tokens</th><th>$</th><th>took</th>'
               '<th></th></tr>' + ''.join(log_rows(items)) + '</table></details>')
    return '\n'.join(out)


def write(cfg, prices_info):
    runs = gather(cfg)
    models, best, value = by_model(runs, cfg)
    cases = [load(p) for p in sorted((EVALS / 'cases').glob('*/case.json'))]
    latest = max((r for r in runs if r.get('prices') and r['prices'] != 'none'), key=lambda r: r.get('collected_at') or '',
                 default=None)
    prices_info = latest['prices'] if latest else 'no runs yet' if prices_info == 'none' else prices_info
    chart = svg(models)
    (EVALS / 'leaderboard.svg').write_text(chart + '\n')
    md = readme(models, best, value, runs, cases, cfg, prices_info)
    (EVALS / 'README.md').write_text(md)
    stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
    body = [f'<!doctype html><html><head><meta charset="utf-8"><title>Reel edit evals</title><style>{CSS}</style></head>'
            f'<body><h1>Model evals: reel editing</h1><p class="muted">Generated {stamp} by reel eval report.</p>',
            chart, md_html(md), '<h2>Runs in full</h2>'] + [run_section(r) for r in sorted(runs, key=lambda r: r['run_id'])]
    body.append(f'<p class="muted">Prices: {esc(prices_info)}. Quality weights {esc(cfg["weights"])}; judge '
                f'{esc(cfg["judge_model"])}.</p><script>{JS}</script></body></html>')
    (EVALS / 'report.html').write_text('\n'.join(body))
    return models, best, value


def md_html(md):
    """The README's own markdown (headings, paragraphs, lists, pipe tables) as HTML; title and image are skipped."""
    def inline(s):
        s = re.sub(r'\*\*([^*]+)\*\*', r'<b>\1</b>', esc(s))
        s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
        return re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2">\1</a>', s)
    out, rows = [], []
    for ln in md.splitlines() + ['']:
        if ln.startswith('|'):
            if not set(ln) <= set('|-'):
                rows.append([c.strip() for c in ln.strip('|').split('|')])
            continue
        if rows:
            head, *rest = rows
            out.append('<table><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in head) + '</tr>' + ''.join(
                '<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in rest) + '</table>')
            rows = []
        if ln.startswith('## '):
            out.append(f'<h2>{inline(ln[3:])}</h2>')
        elif ln.startswith('- '):
            out.append(f'<li>{inline(ln[2:])}</li>')
        elif ln == '---':
            out.append('<hr>')
        elif ln.strip() and not ln.startswith(('# ', '![')):
            out.append(f'<p>{inline(ln)}</p>')
    return '\n'.join(out)


def publish() -> None:
    """Rebuild evals/README.md, leaderboard.svg and report.html from every run folder."""
    from .. import prices
    from .runs import config

    models, best, value = write(config(), prices.info())
    print(f'report: evals/README.md, evals/report.html ({len(models)} model(s))'
          + (f' | best quality {best["model"]}' if best else '') + (f' | best value {value["model"]}' if value else ''))
