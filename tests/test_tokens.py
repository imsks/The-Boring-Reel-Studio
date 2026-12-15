import json
from datetime import UTC, datetime

import pytest

from reelstudio import prices, tokens

BILLED = {'tokenCount': 1000, 'costPerBatch': 1e12, 'batchSize': 1e6}  # = $0.01


def event(typ, t, **data):
    return json.dumps({'type': typ, 'timestamp': f'2026-12-01T10:00:{t:02d}Z', 'data': data})


@pytest.fixture
def copilot_log(tmp_path):
    lines = [
        event('user.message', 0, content='Edit ~/raw.mp4'),
        event('tool.execution_start', 1, toolCallId='a', toolName='bash', arguments={'command': './reel start ~/raw.mp4 --name x'}),
        event('tool.execution_complete', 5, toolCallId='a', success=True, result={'content': 'ok'}),
        event('session.usage_record', 6, usage={'model': 'm1', 'inputTokens': 1000, 'cacheReadTokens': 800, 'outputTokens': 50,
                                                 'copilotUsage': {'tokenDetails': [BILLED]}}),
        event('tool.execution_start', 7, toolCallId='b', toolName='bash', arguments={'command': 'python3 tools/storyboard.py work/x'}),
        event('tool.execution_complete', 9, toolCallId='b', success=True),
        event('session.usage_record', 10, usage={'model': 'm1', 'inputTokens': 2000, 'outputTokens': 10}),
        event('user.message', 11, content='yes'),
        event('session.usage_record', 12, usage={'model': 'm1', 'inputTokens': 2100, 'outputTokens': 10}),
    ]
    p = tmp_path / 'events.jsonl'
    p.write_text('\n'.join(lines) + '\n')
    return p


def test_copilot_log_calls_and_phases(copilot_log):
    prompts, calls, tools = tokens.copilot_events(copilot_log)
    assert [p[1] for p in prompts] == ['Edit ~/raw.mp4', 'yes']
    assert calls[0]['usd'] == pytest.approx(0.01) and calls[1]['usd'] is None
    assert tools[0]['cmd'].startswith('./reel start')
    assert [c['phase'] for c in tokens.phases(prompts, tools, calls)] == ['plan', 'storyboard', 'render']  # old + new commands


@pytest.mark.parametrize('cmd, full', [
    ('./reel render work/x --name x --approved', True),
    ('python3 tools/render.py work/x --approved', True),
    ('./reel render work/x --frames 0-99 --approved', False),
    ('./reel render work/x --name x', False),
])
def test_full_render_detection(cmd, full):
    assert tokens.is_full_render(cmd) is full


def test_totals_breakdown_and_numbers():
    t = datetime(2026, 12, 1, tzinfo=UTC)
    calls = [tokens.call(t, 'a', 100, 50, 0, 10, usd=0.5), tokens.call(t, 'b', 200, 0, 0, 20)]
    for c, p in zip(calls, ('plan', 'qa')):
        c['phase'] = p
    tot = tokens.totals(calls)
    assert (tot['input'], tot['output'], tot['usd'], tot['unpriced'], tot['peak']) == (300, 30, 0.5, 1, 200)
    assert list(tokens.breakdown(calls, 'phase')) == ['plan', 'qa']
    assert (tokens.human(1_234_567), tokens.human(4_200), tokens.human(12)) == ('1.23M', '4.2k', '12')
    assert (tokens.dollars(None), tokens.dollars(1.234, approx=True)) == ('-', '≈$1.23')


def test_cost_uses_cache_rates_and_tiers():
    rates = prices.rates({'prices': {'input_mtok': {'base': 1.0, 'tiers': [{'start': 1000, 'price': 2.0}]},
                                     'cache_read_mtok': 0.1, 'output_mtok': 10.0}}, prompt=5000)
    assert rates['input'] == 2.0
    assert prices.cost(rates, 1_000_000, cached=500_000, out=100_000) == pytest.approx(0.5 * 2.0 + 0.5 * 0.1 + 1.0)
    assert prices.cost(None, 10) is None
