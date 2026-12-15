"""Eval reports, rebuilt from evals/runs/ by `reel eval report` (and after every collect and batch).

  evals/report.html     one self-contained page; per test video: summary, leaderboard, charts (quality vs $, score
                        breakdown, $ per run by pipeline step, time per run), pricing, and every run in full
  evals/README.md       the leaderboards for GitHub, with evals/leaderboard.svg (quality vs $ of the newest video)
"""
import csv
import html
import json
import math
import statistics
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from .. import prices
from ..studio import EVALS
from ..tokens import PHASES, human

RUNS, CASES = EVALS / 'runs', EVALS / 'cases'
GROUPS = ('compliance', 'captions', 'plan', 'media')
GROUP_COLORS = dict(zip(GROUPS, ('#4c78a8', '#54a24b', '#b279a2', '#f58518')))
STEP_COLORS = dict(zip(PHASES, ('#9d9da1', '#4c78a8', '#72b7b2', '#b279a2', '#f58518', '#e45756', '#54a24b', '#eeca3b')))
VENDORS = (('claude', 'Anthropic'), ('gpt', 'OpenAI'), ('gemini', 'Google'), ('grok', 'xAI'), ('mai', 'Microsoft'))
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


def rate(v):
    """A list price per 1M tokens: $0.10, $0.075, $3.75."""
    if v is None:
        return '-'
    s = f'{v:.3f}'.rstrip('0')
    return f'${s}{"0" * max(0, 2 - len(s.split(".")[1]))}'


def mean(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


# --- data ------------------------------------------------------------------------------------------------------------

def ratings():
    out = defaultdict(list)
    if (EVALS / 'ratings.csv').exists():
        with (EVALS / 'ratings.csv').open() as f:
            for r in csv.DictReader(f):
                out[r['run_id']].append(int(r['score']))
    return out


def gather(cfg):
    """Every collected run with its scores, judge verdict, human ratings and quality (0-100)."""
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


def vendor(model, catalog):
    m = catalog.get(model)
    return (m or {}).get('vendor') or next((v for prefix, v in VENDORS if model.startswith(prefix)), '-')


def by_model(runs, cfg, catalog):
    """One row per model (averaged over its runs of one video), best first; plus the best and best-value model."""
    groups = defaultdict(list)
    for r in runs:
        groups[r['model']].append(r)
    out = []
    for m, rs in groups.items():
        q = [r['quality'] for r in rs if r['quality'] is not None]
        usd = mean([r['usd'] for r in rs])
        stepped = [r for r in rs if any(p in (r.get('phases') or {}) for p in PHASES)]
        out.append({'model': m, 'vendor': vendor(m, catalog), 'runs': rs, 'n': len(rs), 'q': mean(q),
                    'qmin': min(q) if q else None, 'qmax': max(q) if q else None, 'usd': usd,
                    'tokens': mean([r['tokens'] for r in rs]), 'calls': mean([r['totals'].get('calls') for r in rs]),
                    'input': mean([r['totals'].get('input') for r in rs]), 'cached': mean([r['totals'].get('cached') for r in rs]),
                    'output': mean([r['totals'].get('output') for r in rs]),
                    'parts': {k: mean([r['parts'][k] for r in rs]) for k in ('auto', 'judge', 'human')},
                    'groups': {g: mean([(r['sc'].get('groups') or {}).get(g) for r in rs]) for g in GROUPS},
                    'per_s': mean([r['tokens'] / r['seconds'] for r in rs if r.get('seconds')]),
                    'usd_per_s': mean([r['usd'] / r['seconds'] for r in rs if r.get('seconds') and r['usd'] is not None]),
                    'peak': max((r['totals'].get('peak') or 0 for r in rs), default=0) or None,
                    'limit': max((r['totals'].get('limit') or 0 for r in rs), default=0) or None,
                    'wall': mean([r.get('wall_s') for r in rs]), 'clean': all(r['clean'] for r in rs),
                    'value': mean(q) / usd if q and usd else None, 'partial': any(r['partial'] for r in rs),
                    'statuses': sorted({r['status'] for r in rs}),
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


def cases_with_runs(runs):
    """[(case, its runs)], the most recently run video first; cases without runs last."""
    by_case = defaultdict(list)
    for r in runs:
        by_case[r['case']].append(r)
    cases = [load(p) for p in sorted(CASES.glob('*/case.json'))]
    newest = lambda c: max((r.get('collected_at') or '' for r in by_case[c['id']]), default='')  # noqa: E731
    return [(c, by_case[c['id']]) for c in sorted(cases, key=newest, reverse=True)]


# --- charts (inline SVG) ---------------------------------------------------------------------------------------------

def svg_open(w, h):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            'font-family="-apple-system, Helvetica, Arial, sans-serif" font-size="12">',
            '<rect width="100%" height="100%" fill="#fff"/>']


def scatter(models):
    """Quality vs $ per run (log scale) with the Pareto line: up and to the left is better."""
    pts = [m for m in models if m['q'] is not None and m['usd']]
    w, h, left, right, top, bottom = 760, 420, 70, 150, 30, 60
    if not pts:
        return '<p class="muted">No scored runs yet.</p>'
    lo, hi = math.log10(min(m['usd'] for m in pts)) - 0.15, math.log10(max(m['usd'] for m in pts)) + 0.15
    if hi - lo < 0.6:
        lo, hi = (lo + hi) / 2 - 0.3, (lo + hi) / 2 + 0.3
    x = lambda usd: left + (math.log10(usd) - lo) / (hi - lo) * (w - left - right)  # noqa: E731
    y = lambda q: top + (100 - q) / 100 * (h - top - bottom)  # noqa: E731
    out = svg_open(w, h)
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
        out.append(f'<circle cx="{x(m["usd"]):.1f}" cy="{y(m["q"]):.1f}" r="6" fill="{color}"><title>{esc(m["model"])}: '
                   f'quality {num(m["q"])}, {dollars(m["usd"])} per run</title></circle>'
                   f'<text x="{x(m["usd"]) + 9:.1f}" y="{y(m["q"]) - 8:.1f}" fill="#222">{esc(m["model"])}</text>')
    out.append('</svg>')
    return '\n'.join(out)


def bars(rows, keys, colors, fmt, stacked=True, scale=None):
    """Horizontal bars, one row per label: segments stacked (with a total) or one thin bar per key (0-`scale`)."""
    rows = [(label, v) for label, v in rows if any(v.get(k) for k in keys)]
    if not rows:
        return '<p class="muted">No data yet.</p>'
    used = [k for k in keys if any(v.get(k) for _, v in rows)]
    label_w, bar_w, top = 170, 460, 34
    row_h = 26 if stacked else 8 * len(used) + 12
    w, h = label_w + bar_w + 90, top + row_h * len(rows) + 6
    vmax = scale or max(sum(v.get(k) or 0 for k in used) if stacked else max(v.get(k) or 0 for k in used)
                        for _, v in rows) or 1
    out, lx = svg_open(w, h), label_w
    for k in used if len(used) > 1 else []:  # legend
        out.append(f'<rect x="{lx}" y="8" width="12" height="12" fill="{colors[k]}"/><text x="{lx + 16}" y="18" '
                   f'fill="#444">{esc(k)}</text>')
        lx += 30 + 7 * len(k)
    for i, (label, v) in enumerate(rows):
        y0 = top + i * row_h
        out.append(f'<text x="{label_w - 8}" y="{y0 + row_h / 2 + 4:.1f}" text-anchor="end" fill="#222">{esc(label)}</text>')
        x0 = label_w
        for j, k in enumerate(used):
            val = v.get(k) or 0
            bw = max(0.0, val) / vmax * bar_w
            ry, rh = (y0 + 3, row_h - 8) if stacked else (y0 + 4 + 8 * j, 6)
            rx = x0 if stacked else label_w
            out.append(f'<rect x="{rx:.1f}" y="{ry}" width="{bw:.1f}" height="{rh}" fill="{colors[k]}">'
                       f'<title>{esc(label)} · {esc(k)}: {esc(fmt(val))}</title></rect>')
            if stacked:
                x0 += bw
            elif v.get(k) is not None:
                out.append(f'<text x="{label_w + bw + 4:.1f}" y="{ry + 6}" font-size="9" fill="#555">{esc(fmt(val))}</text>')
        if stacked:
            total = sum(v.get(k) or 0 for k in used)
            out.append(f'<text x="{x0 + 6:.1f}" y="{y0 + row_h / 2 + 4:.1f}" fill="#222">{esc(fmt(total))}</text>')
    out.append('</svg>')
    return '\n'.join(out)


# --- the page --------------------------------------------------------------------------------------------------------

CSS = """body{font:14px/1.45 -apple-system,Helvetica,Arial,sans-serif;margin:24px auto;max-width:1240px;color:#222;padding:0 16px}
h1{margin-bottom:4px}h2{margin-top:40px;border-bottom:2px solid #eee;padding-bottom:6px}h3{margin-top:28px}
table{border-collapse:collapse;margin:8px 0 16px;width:100%}th,td{border-bottom:1px solid #eee;padding:5px 7px;text-align:left;
vertical-align:top}th{background:#fafafa;font-weight:600}td.n,th.n{text-align:right;white-space:nowrap}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:16px 0}
.card{border:1px solid #e5e5e5;border-radius:10px;padding:12px 14px;background:#fcfcfc}.card .k{color:#777;font-size:12px}
.card .v{font-size:20px;font-weight:650;margin:2px 0}.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(560px,1fr));
gap:12px 24px}.chart h4{margin:12px 0 4px}svg{max-width:100%;height:auto}details.run{border:1px solid #ddd;border-radius:8px;
margin:12px 0;padding:8px 12px}details.run>summary{cursor:pointer;font-weight:600}.bad{color:#c0392b}.ok{color:#2a8f4a}
.muted{color:#888}.tag{display:inline-block;font-size:11px;border-radius:9px;padding:0 7px;margin-left:4px;background:#eef3ec;
color:#2a6b3a}.tag.warn{background:#fdecea;color:#a33}pre{white-space:pre-wrap;margin:0;font:12px/1.4 Menlo,monospace}
img{max-width:100%;border:1px solid #ddd}.bar{display:inline-block;height:8px;background:#2a8f4a;vertical-align:middle}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:4px 16px}tr.user td{background:#f3f7ff}
tr.note td{background:#fff8e6}.filters label{margin-right:12px}table.log{table-layout:fixed}table.log td{overflow-wrap:anywhere}
table.log td.n{white-space:normal}table.log code,table.log pre{white-space:pre-wrap;overflow-wrap:anywhere}
nav a{margin-right:14px}.golden{float:right;width:300px;margin:0 0 12px 16px}td.m{white-space:nowrap}.scroll{overflow-x:auto}"""

JS = """document.querySelectorAll('.filters input').forEach(function(cb){cb.addEventListener('change',function(){
var t=cb.closest('details');t.querySelectorAll('tr.'+cb.value).forEach(function(r){r.style.display=cb.checked?'':'none'})})});"""


def tags(m):
    out = [('Pareto', m['pareto'], ''), ('flagged', not m['clean'], 'warn'), ('partial', m['partial'], 'warn')]
    out += [(s, True, 'warn') for s in m['statuses'] if s != 'complete']
    return ''.join(f'<span class="tag {c}">{esc(t)}</span>' for t, on, c in out if on)


def cards(models, best, value, runs):
    priced = [m for m in models if m['usd'] is not None]
    cheapest = min(priced, key=lambda m: m['usd'], default=None)
    fastest = min((m for m in models if m['wall']), key=lambda m: m['wall'], default=None)
    spend = sum(r['usd'] or 0 for r in runs)
    items = [('Best quality', best and f'{best["model"]}', best and f'{best["q"]:.0f}/100 · {dollars(best["usd"])} per run'),
             ('Best value', value and value['model'], value and f'{value["value"]:.0f} quality points per $'),
             ('Cheapest', cheapest and cheapest['model'], cheapest and f'{dollars(cheapest["usd"])} per run'),
             ('Fastest', fastest and fastest['model'], fastest and f'{mmss(fastest["wall"])} per run'),
             ('Spent on this video', dollars(spend), f'{len(runs)} run(s), {len(models)} model(s)')]
    return '<div class="cards">' + ''.join(
        f'<div class="card"><div class="k">{esc(k)}</div><div class="v">{esc(v or "-")}</div><div class="muted">{esc(s or "")}'
        f'</div></div>' for k, v, s in items) + '</div>'


def leaderboard(models):
    head = ('<div class="scroll"><table><tr><th>#</th><th>model</th><th>vendor</th><th class="n">quality</th>'
            '<th class="n">auto · judge · human</th>'
            + ''.join(f'<th class="n">{g}</th>' for g in GROUPS)
            + '<th class="n">$ per run</th><th class="n">tokens</th><th class="n">time</th><th class="n">points per $</th><th></th></tr>')
    rows = []
    for i, m in enumerate(models, 1):
        rng = f' <span class="muted">({m["qmin"]:.0f}-{m["qmax"]:.0f})</span>' if m['n'] > 1 and m['qmin'] is not None else ''
        rows.append(f'<tr><td>{i}</td><td class="m"><b>{esc(m["model"])}</b>{" ×" + str(m["n"]) if m["n"] > 1 else ""}</td>'
                    f'<td>{esc(m["vendor"])}</td><td class="n"><b>{num(m["q"])}</b>{rng}</td><td class="n">'
                    + ' · '.join(num(m['parts'][k]) for k in ('auto', 'judge', 'human')) + '</td>'
                    + ''.join(f'<td class="n">{num(m["groups"][g])}</td>' for g in GROUPS)
                    + f'<td class="n">{dollars(m["usd"])}</td><td class="n">{human(m["tokens"])}</td>'
                    f'<td class="n">{mmss(m["wall"])}</td><td class="n">{num(m["value"])}</td><td>{tags(m)}</td></tr>')
    return head + ''.join(rows) + '</table></div>'


def charts(models):
    order = [m for m in models if m['q'] is not None]
    steps = [(m['model'], m['steps'] or {'other': m['usd']}) for m in models if m['usd']]
    blocks = [('Quality vs $ per run (up and to the left is better)', scatter(models)),
              ('Score breakdown (0-100 per group)', bars([(m['model'], m['groups']) for m in order], GROUPS, GROUP_COLORS,
                                                         lambda v: f'{v:.0f}', stacked=False, scale=100)),
              ('$ per run, by pipeline step', bars(steps, [*PHASES, 'other'], {**STEP_COLORS, 'other': '#bbb'}, dollars)),
              ('Wall time per run', bars([(m['model'], {'time': m['wall']}) for m in models if m['wall']], ['time'],
                                         {'time': '#4c78a8'}, mmss))]
    return '<div class="charts">' + ''.join(f'<div class="chart"><h4>{esc(t)}</h4>{c}</div>' for t, c in blocks) + '</div>'


def pricing(models, catalog):
    """List prices (Copilot's catalogue) next to what each run was actually billed, and what longer videos would cost."""
    rows = []
    for m in models:
        entry = prices.lookup(m['model'], 'copilot')
        r = prices.rates(entry) or {}
        ctx = (entry or {}).get('context')
        eff = m['usd'] / m['tokens'] * 1e6 if m['usd'] is not None and m['tokens'] else None
        cache = (m['cached'] or 0) / m['input'] if m['input'] else None
        later = [f'{dollars(m["usd_per_s"] * s)}' if m['usd_per_s'] is not None else '-' for s in (30, 60, 90)]
        rows.append(f'<tr><td class="m"><b>{esc(m["model"])}</b></td><td>{esc(m["vendor"])}</td>'
                    + ''.join(f'<td class="n">{rate(r.get(f))}</td>' for f in prices.FIELDS)
                    + f'<td class="n">{human(ctx) if ctx else "-"}</td><td class="n">{human(m["input"])} / {human(m["output"])}</td>'
                    f'<td class="n">{"-" if cache is None else f"{cache:.0%}"}</td><td class="n"><b>{dollars(m["usd"])}</b></td>'
                    f'<td class="n">{"-" if eff is None else f"${eff:.2f}"}</td>' + ''.join(f'<td class="n">{x}</td>' for x in later)
                    + '</tr>')
    return ('<div class="scroll"><table><tr><th>model</th><th>vendor</th><th class="n">input</th><th class="n">cached</th>'
            '<th class="n">cache write</th><th class="n">output</th><th class="n">context</th><th class="n">tokens in / out per run</th>'
            '<th class="n">cache hits</th><th class="n">billed per run</th><th class="n">effective per 1M</th>'
            '<th class="n">30 s video</th><th class="n">60 s</th><th class="n">90 s</th></tr>' + ''.join(rows) + '</table></div>'
            '<p class="muted">List prices are $ per 1M tokens from Copilot\'s model catalogue (public price lists for models it no '
            'longer offers). "Billed per run" is what Copilot '
            'charged for each call of the run (AI credits, $0.01 each), averaged over the model\'s runs; most input is re-sent '
            'context, so cache hits decide the bill. Longer videos are scaled from this run by length.</p>')


def flags(r):
    return ' '.join(f for f, on in (('HARD FAIL', r['sc'].get('hard_fail')), ('CONTAMINATED', r['sc'].get('contaminated')),
                                    ('partial', r['partial'])) if on)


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
        out.append('<h4>Per step</h4><table><tr><th>step</th><th class="n">calls</th><th class="n">input</th>'
                   '<th class="n">cached</th><th class="n">output</th><th class="n">$</th></tr>' + ''.join(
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
    for title, p in images:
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


def case_section(case, models, best, value, runs, catalog):
    golden = CASES / case['id'] / 'golden.jpg'
    img = (f'<a href="{esc(golden.relative_to(EVALS))}"><img class="golden" src="{esc(golden.relative_to(EVALS))}" '
           'alt="the approved edit"></a>') if golden.exists() else ''
    return '\n'.join([
        f'<h2 id="{esc(case["id"])}">{esc(case["title"])}</h2>', img,
        f'<p>Test video <b>{esc(case["id"])}</b>: {case["end"] - case["start"]:.0f} s clip, look '
        f'<code>{esc(case.get("preset"))}</code>. Every model got the same prompt and the same scripted replies (first '
        f'storyboard: <i>{esc(case["replies"][0])}</i>, next storyboard: <i>{esc(case["replies"][1])}</i>). The picture on '
        'the right is the approved edit the runs are scored against.</p>',
        cards(models, best, value, runs), '<h3>Leaderboard</h3>', leaderboard(models), '<h3>Charts</h3>', charts(models),
        '<h3>Pricing</h3>', pricing(models, catalog), '<h3>Every run</h3>',
        *[run_section(r) for r in sorted(runs, key=lambda r: (r['model'], r['run_id']))]])


def readme(sections, cfg, prices_info):
    out = ['# Model evals: reel editing', '',
           'Each model edits the same test video in Copilot CLI with the same scripted replies (a change request, then '
           '"yes"); every run is scored. Full report with charts, pricing and every run\'s log: '
           '[report.html](report.html) (open it locally). Generated by `reel eval report` - do not edit by hand.', '']
    if sections:
        out += ['![quality vs $ per run](leaderboard.svg)', '']
    for case, models, best, value, _ in sections:
        out += [f'## {case["title"]} ({case["end"] - case["start"]:.0f} s)', '']
        if best:
            out += [f'**Best quality:** {best["model"]} ({best["q"]:.0f}/100, {dollars(best["usd"])} per run)'
                    + (f' · **Best value:** {value["model"]} ({value["value"]:.0f} points per $)' if value else ''), '']
        out += ['| # | model | quality | auto · judge · human | $ per run | time | points per $ |', '|---|---|---|---|---|---|---|']
        out += [f'| {i} | {m["model"]} | **{num(m["q"])}** | ' + ' · '.join(num(m['parts'][k]) for k in ('auto', 'judge', 'human'))
                + f' | {dollars(m["usd"])} | {mmss(m["wall"])} | {num(m["value"])} |' for i, m in enumerate(models, 1)]
        out.append('')
    out += ['---', quality_note(cfg, prices_info), '']
    return '\n'.join(out)


def quality_note(cfg, prices_info):
    return (f'Quality = {cfg["weights"]["auto"]:.0%} automated checks + {cfg["weights"]["judge"]:.0%} LLM judge '
            f'({cfg["judge_model"]}) + {cfg["weights"]["human"]:.0%} blind human rating; missing parts are left out '
            '("partial"). Rendering before "yes" caps a run at 30; runs that opened the approved edit are flagged and win no '
            f'badge. $ = AI credits Copilot billed per call ($0.01 each), else list price. Prices: {prices_info}. '
            'How it works: docs/TECHNICAL.md section 13.')


def write(cfg, prices_info):
    runs = gather(cfg)
    catalog = {m['id']: m for m in prices.copilot_models()}
    sections = []
    for case, case_runs in cases_with_runs(runs):
        models, best, value = by_model(case_runs, cfg, catalog)
        sections.append((case, models, best, value, case_runs))
    latest = max((r for r in runs if r.get('prices') and r['prices'] != 'none'), key=lambda r: r.get('collected_at') or '',
                 default=None)
    prices_info = latest['prices'] if latest else 'no runs yet' if prices_info == 'none' else prices_info
    (EVALS / 'leaderboard.svg').write_text(scatter(sections[0][1] if sections else []) + '\n')
    (EVALS / 'README.md').write_text(readme(sections, cfg, prices_info))
    stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
    nav = ''.join(f'<a href="#{esc(c["id"])}">{esc(c["title"])}</a>' for c, *_ in sections)
    body = [f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<title>Model evals: reel editing</title><style>{CSS}</style></head><body><h1>Model evals: reel editing</h1>'
            f'<p class="muted">Generated {stamp} by reel eval report · {len(runs)} run(s) on {len(sections)} video(s)</p>'
            f'<nav>{nav}</nav>']
    body += [case_section(case, models, best, value, case_runs, catalog) for case, models, best, value, case_runs in sections]
    body.append(f'<hr><p class="muted">{esc(quality_note(cfg, prices_info))}</p><script>{JS}</script></body></html>')
    (EVALS / 'report.html').write_text('\n'.join(body))
    return sections


def publish() -> None:
    """Rebuild evals/report.html, README.md and leaderboard.svg from every run folder."""
    from .runs import config

    sections = write(config(), prices.info())
    for case, models, best, value, _ in sections:
        print(f'report: {case["id"]}: {len(models)} model(s)' + (f' | best quality {best["model"]}' if best else '')
              + (f' | best value {value["model"]}' if value else ''))
    print('-> evals/report.html, evals/README.md')
