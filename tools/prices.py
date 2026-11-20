#!/usr/bin/env python3
"""Live LLM token prices (no API key), cached for a day.

  python3 tools/prices.py claude-opus-5.5 gpt-5.5 [--agent copilot] [--refresh]   # $ per 1M tokens + context window

Sources, first match wins: Copilot's own model catalogue (prices in AI credits, read from the CLI's start-up log -
no model call), pydantic genai-prices, models.dev. Copilot session logs carry the exact billed rate of every call,
so tools/tokens.py only needs these for calls without one and for forecasts. Offline -> the last downloaded copy;
never downloaded -> unknown (None, never 0). REEL_PRICES_OFFLINE=1 skips the network.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def copilot_catalog():
    """Copilot's model list as JSON bytes: the CLI logs it at start-up; an unknown --model makes it exit right after."""
    if os.environ.get('REEL_PRICES_OFFLINE') or not shutil.which('copilot'):
        return None
    with tempfile.TemporaryDirectory() as td:
        try:
            subprocess.run(['copilot', '-p', 'hi', '--model', 'reel-tools-list-models', '--no-custom-instructions',
                            '--allow-all-tools', '--log-level', 'debug', '--log-dir', td], cwd=td, capture_output=True,
                           timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            return None
        for log in Path(td).glob('*.log'):
            for line in log.open(errors='ignore'):
                if 'from CAPI' in line and '"models"' in line:
                    models = json.loads(line[line.index('{'):])['models']
                    return (models if isinstance(models, str) else json.dumps(models)).encode()
    return None


FEEDS = {
    'copilot': copilot_catalog,
    'genai-prices': 'https://raw.githubusercontent.com/pydantic/genai-prices/main/prices/new_data/v2/data_slim.json',
    'models.dev': 'https://models.dev/api.json',
}
CACHE = Path(os.environ.get('REEL_PRICES_CACHE') or Path.home() / '.cache' / 'reel-tools')
TTL = 24 * 3600
AGENT_PROVIDER = {'copilot': 'github-copilot', 'claude-code': 'anthropic'}
VENDOR = [('claude', 'anthropic'), ('gpt', 'openai'), ('o1', 'openai'), ('o3', 'openai'), ('o4', 'openai'),
          ('codex', 'openai'), ('gemini', 'google'), ('grok', 'x-ai'), ('kimi', 'moonshotai'), ('mistral', 'mistral'),
          ('deepseek', 'deepseek')]
MODELS_DEV_ID = {'x-ai': 'xai'}
FIELDS = ('input', 'cache_read', 'cache_write', 'output')
_loaded = {}


def download(url):
    if os.environ.get('REEL_PRICES_OFFLINE'):
        return None
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'reel-tools/1.0'})  # models.dev 403s without one
        return urllib.request.urlopen(req, timeout=30).read()
    except Exception:  # python.org builds can lack root certificates
        try:
            return subprocess.run(['curl', '-fsSL', '-A', 'reel-tools/1.0', url], capture_output=True, check=True,
                                  timeout=90).stdout
        except Exception:
            return None


def feed(name, refresh=False):
    """-> (data, info): cache younger than a day, else the network, else the last good copy; (None, {}) if none."""
    if name in _loaded and not refresh:
        return _loaded[name]
    path, info_path = CACHE / f'{name}.json', CACHE / f'{name}.info.json'
    if refresh or not path.exists() or time.time() - path.stat().st_mtime > TTL:
        raw = FEEDS[name]() if callable(FEEDS[name]) else download(FEEDS[name])
        try:
            json.loads(raw or b'')
        except ValueError:
            raw = None
        if raw:
            CACHE.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            url = FEEDS[name] if isinstance(FEEDS[name], str) else 'copilot CLI start-up log'
            info_path.write_text(json.dumps({'feed': name, 'url': url, 'sha256': hashlib.sha256(raw).hexdigest()[:12],
                                             'fetched_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%MZ')}))
        elif path.exists():
            print(f'warning: {name} price feed unreachable - using the copy cached at '
                  f'{datetime.fromtimestamp(path.stat().st_mtime):%Y-%m-%d %H:%M}', file=sys.stderr)
    data = json.loads(path.read_text()) if path.exists() else None
    info = json.loads(info_path.read_text()) if data is not None and info_path.exists() else {}
    _loaded[name] = (data, info)
    return _loaded[name]


def matches(rule, s):
    if 'or' in rule:
        return any(matches(r, s) for r in rule['or'])
    if 'and' in rule:
        return all(matches(r, s) for r in rule['and'])
    if 'equals' in rule:
        return s == rule['equals']
    if 'starts_with' in rule:
        return s.startswith(rule['starts_with'])
    if 'ends_with' in rule:
        return s.endswith(rule['ends_with'])
    if 'contains' in rule:
        return rule['contains'] in s
    if 'regex' in rule:
        return re.search(rule['regex'], s) is not None
    return False


def providers(name, agent):
    order = [AGENT_PROVIDER.get(agent)] + [p for prefix, p in VENDOR if name.startswith(prefix)]
    return [p for i, p in enumerate(order) if p and p not in order[:i]]


def models_dev(name, order, refresh=False):
    data, info = feed('models.dev', refresh)
    for prov in order:
        models = ((data or {}).get(MODELS_DEV_ID.get(prov, prov)) or {}).get('models') or {}
        key = name if name in models else name.replace('.', '-')
        if key in models:
            return prov, key, models[key], info
    return None


def from_models_dev(cost):
    """models.dev cost block -> genai-prices style prices (context tiers become {base, tiers})."""
    out = {}
    for f in FIELDS:
        tiers = [{'start': t['tier']['size'], 'price': t[f]} for t in cost.get('tiers') or []
                 if f in t and (t.get('tier') or {}).get('type') == 'context']
        if cost.get(f) is not None:
            out[f + '_mtok'] = {'base': cost[f], 'tiers': tiers} if tiers else cost[f]
    return out


def from_copilot(tp):
    """Copilot token_prices (AI credits per batch, 100 credits = $1) -> genai-prices style; long context as a tier."""
    scale = 1e6 / (tp.get('batch_size') or 1e6) / 100
    base, long = tp.get('default') or {}, tp.get('long_context') or {}
    out = {}
    for f in FIELDS:
        v = base.get(f + '_price')
        if v is None:
            continue
        hi = long.get(f + '_price')
        out[f + '_mtok'] = ({'base': v * scale, 'tiers': [{'start': base['max_prompt_tokens'], 'price': hi * scale}]}
                            if hi is not None and hi != v and base.get('max_prompt_tokens') else v * scale)
    return out


def copilot_models(refresh=False):
    """Chat models you can pick in Copilot, from its catalogue ([] when the CLI is missing or offline)."""
    data, _ = feed('copilot', refresh)
    return [m for m in data or [] if m.get('model_picker_enabled') and (m.get('capabilities') or {}).get('type') == 'chat']


def lookup(model, agent=None, refresh=False):
    """-> {'source', 'prices', 'context', 'fetched_at'} from the first source that lists `model`, or None."""
    name = model.split('/')[-1].lower()
    if agent == 'copilot':
        data, info = feed('copilot', refresh)
        m = next((m for m in data or [] if m.get('id') == name), None)
        if m and (m.get('billing') or {}).get('token_prices'):
            return {'source': f'copilot catalog {name}', 'prices': from_copilot(m['billing']['token_prices']),
                    'context': ((m.get('capabilities') or {}).get('limits') or {}).get('max_prompt_tokens'),
                    'fetched_at': info.get('fetched_at')}
    order = providers(name, agent)
    data, info = feed('genai-prices', refresh)
    for prov in order:
        catalog = next((p for p in data or [] if p['id'] == prov), {})
        m = next((m for m in catalog.get('models', []) if m['id'] == name or matches(m.get('match', {}), name)), None)
        if m:
            ctx = m.get('context_window')
            if ctx is None:
                hit = models_dev(name, [prov], refresh)
                ctx = (hit[2].get('limit') or {}).get('context') if hit else None
            return {'source': f"genai-prices {prov}/{m['id']}", 'prices': m['prices'], 'context': ctx,
                    'fetched_at': info.get('fetched_at')}
    hit = models_dev(name, order, refresh)
    if hit and hit[2].get('cost'):
        prov, key, m, info = hit
        return {'source': f'models.dev {prov}/{key}', 'prices': from_models_dev(m['cost']),
                'context': (m.get('limit') or {}).get('context'), 'fetched_at': info.get('fetched_at')}
    return None


def rates(entry, at=None, prompt=0):
    """USD per 1M tokens of each kind, valid on `at` (datetime) for a call with `prompt` input tokens."""
    if not entry:
        return None
    prices = entry['prices']
    if isinstance(prices, list):  # dated price changes; time-of-day discounts are ignored
        day = (at or datetime.now(timezone.utc)).strftime('%Y-%m-%d')
        valid = [p for p in prices if 'start_time' not in (p.get('constraint') or {})
                 and (p.get('constraint') or {}).get('start_date', '') <= day]
        prices = (valid or prices)[-1]['prices']
    out = {}
    for f in FIELDS:
        v = prices.get(f + '_mtok')
        if isinstance(v, dict):
            v = max((t for t in v.get('tiers', []) if prompt >= t['start']), key=lambda t: t['start'],
                    default={'price': v.get('base')})['price']
        out[f] = v
    return out


def cost(r, inp, cached=0, written=0, out=0):
    """USD for one call: uncached input, cache reads, cache writes and output at their own rates; None if unknown."""
    if not r or r.get('input') is None or (out and r.get('output') is None):
        return None
    cr = r['input'] if r.get('cache_read') is None else r['cache_read']
    cw = r['input'] if r.get('cache_write') is None else r['cache_write']  # no write surcharge -> plain input
    return (max(0, inp - cached - written) * r['input'] + cached * cr + written * cw + out * (r.get('output') or 0)) / 1e6


def price(model, agent, inp, cached=0, written=0, out=0, at=None):
    entry = lookup(model, agent)
    return cost(rates(entry, at, inp), inp, cached, written, out) if entry else None


def info():
    """Feeds used so far, for report footers: 'genai-prices 2026-11-20T08:00Z (sha 1a2b...)'."""
    return ', '.join(f"{i['feed']} {i['fetched_at']} (sha {i['sha256']})" for _, i in _loaded.values() if i) or 'none'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('models', nargs='+')
    ap.add_argument('--agent', default='copilot', help='copilot | claude-code (picks the provider catalog)')
    ap.add_argument('--refresh', action='store_true', help='download the feeds now')
    a = ap.parse_args()
    print(f'{"model":<22}{"in":>8}{"cached":>8}{"write":>8}{"out":>8}{"context":>10}  source   ($ per 1M tokens)')
    for m in a.models:
        e = lookup(m, a.agent, a.refresh)
        r = rates(e) or {}
        cells = ''.join(f'{"-" if r.get(f) is None else f"{r[f]:g}":>8}' for f in FIELDS)
        ctx = f'{e["context"] // 1000}k' if e and e.get('context') else '-'
        missing = '' if e else 'not in any feed' if feed('genai-prices')[0] else 'no price feed (offline, never downloaded)'
        print(f'{m:<22}{cells}{ctx:>10}  {e["source"] if e else missing}')
    print(f'prices: {info()}')


if __name__ == '__main__':
    main()
