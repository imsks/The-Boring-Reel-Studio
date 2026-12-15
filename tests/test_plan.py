import json
from pathlib import Path

import pytest

from reelstudio import plan
from reelstudio.plan import (
    PlanError,
    apply_preset,
    auto_zooms,
    check,
    compile_plan,
    compile_project,
    load_catalog,
    overlay_sounds,
    parse_captions,
    resolve_tree,
    resolver,
)
from reelstudio.studio import DEFAULTS, OVERLAYS, Profile, Project

FIXTURE = Path(__file__).parent / 'fixtures' / 'talking_head'
WORDS = [{'i': i, 'w': w, 's': i * 1.0, 'e': i * 1.0 + 0.6} for i, w in enumerate('one two three. four five six'.split())]


def test_compiles_the_golden_fixture_byte_for_byte():
    """expected_edit.json was written by the pre-refactor tools/build_edit.py."""
    edit = compile_plan(json.loads((FIXTURE / 'plan.json').read_text()), json.loads((FIXTURE / 'words.json').read_text()),
                        captions_text=(FIXTURE / 'captions.txt').read_text(), meta=json.loads((FIXTURE / 'meta.json').read_text())).edit
    assert json.dumps(edit, ensure_ascii=False, indent=1) == (FIXTURE / 'expected_edit.json').read_text()


def test_compile_project_writes_edit_json(tmp_path):
    for f in FIXTURE.iterdir():
        (tmp_path / f.name).write_bytes(f.read_bytes())
    (tmp_path / 'edit.json').unlink(missing_ok=True)
    result = compile_project(Project(tmp_path), Profile(DEFAULTS))
    assert (tmp_path / 'edit.json').exists()
    assert result.summary.startswith('edit.json: 16.40s @ 30fps | 9 caption chunks')


@pytest.mark.parametrize('ref, seconds', [('@2', 2.0), ('@2e', 2.6), ('@2+0.25', 2.25), ('@2e-0.1', 2.5), (1.5, 1.5)])
def test_word_references(ref, seconds):
    assert resolver(WORDS)(ref) == seconds


def test_bad_references_name_the_key_and_only_time_keys_resolve():
    res = resolver(WORDS)
    with pytest.raises(PlanError, match='bad time reference'):
        resolve_tree({'overlays': [{'s': 'soon'}]}, res)
    with pytest.raises(PlanError, match=r'overlays\[0\]\.e.*words 0-5'):
        resolve_tree({'overlays': [{'e': '@99'}]}, res)
    out = resolve_tree({'s': '@1', 'text': '@1', 'items': [{'at': '@2', 'hlAt': '@3e'}]}, res)
    assert out == {'s': 1.0, 'text': '@1', 'items': [{'at': 2.0, 'hlAt': 3.6}]}


def test_captions_one_to_one_spread_and_keywords():
    first, second = parse_captions('# comment\n0-2 | one *two three*\n\n3-5 | four five six seven\n', WORDS)
    assert [w['w'] for w in first['words']] == ['one', 'two', 'three']
    assert [w.get('hl', False) for w in first['words']] == [False, True, True]
    assert first['words'][1]['s'] == 1.0  # same word count: transcript timings
    assert len(second['words']) == 4 and second['words'][-1]['e'] == pytest.approx(5.6)  # spread over the span
    assert first['e'] == second['s'] == 2.96  # gap < 0.7 s: the caption stays up until the next one takes over
    with pytest.raises(PlanError, match='captions line 1'):
        parse_captions('x-2 | oops', WORDS)


def test_auto_zooms_cut_at_sentence_ends():
    chunks = parse_captions('0-2 | one two three.\n3-5 | four five six', WORDS)
    assert auto_zooms(chunks, WORDS, 6.0) == [{'s': 0.0, 'e': 2.8, 'scale': 1.1, 'mode': 'cut'}]


def test_preset_fills_unset_keys_and_merges_dicts():
    merged = apply_preset({'preset': 'talking-head', 'captions': {'size': 60}, 'tail': 1})
    assert merged['tail'] == 1 and merged['progressBar'] is True
    assert merged['captions'] == {'style': 'bold-caps', 'y': 0.78, 'size': 60, 'active': 'bump'}
    with pytest.raises(PlanError, match='unknown preset'):
        apply_preset({'preset': 'nope'})


def test_overlay_must_end_after_it_starts():
    with pytest.raises(PlanError, match='ends before it starts'):
        compile_plan({'overlays': [{'type': 'title', 's': 2, 'e': 1}]}, WORDS, meta={'duration': 6})


def test_brand_sets_a_missing_theme_and_restyles_only_that_theme():
    plain = compile_plan({}, WORDS, meta={'duration': 6}, brand=('default', {'accent': '#FF0000'})).edit
    assert plain['theme'] == 'default' and plain['brand'] == {'accent': '#FF0000'}
    other = compile_plan({'theme': 'cinema'}, WORDS, meta={'duration': 6}, brand=('default', {'accent': '#FF0000'})).edit
    assert other['theme'] == 'cinema' and 'brand' not in other


def test_sounds_come_from_the_catalogue():
    cat = load_catalog()
    assert overlay_sounds({'type': 'chip', 's': 1}, cat) == [{'t': 1, 'name': 'swoosh_soft', 'gain': 0.45}]
    assert overlay_sounds({'type': 'chip', 's': 1, 'sfx': None}, cat) == []
    resume = overlay_sounds({'type': 'resume', 's': 0, 'items': [{'at': 1, 'mark': True}, {'at': 2}], 'stamp': {'at': 3}}, cat)
    assert [(s['name'], s['t']) for s in resume] == [('paper_page', 0), ('scribble', 1.25), ('impact', 3)]
    term = overlay_sounds({'type': 'terminal', 's': 0, 'cps': 10, 'lines': [{'text': 'npm i', 'at': 1}]}, cat)
    assert term[-1] == {'t': 1, 'name': 'typing', 'gain': 0.3, 'dur': 0.5}


def test_catalogue_kinds_and_custom_components(tmp_path, monkeypatch):
    cat = load_catalog()
    assert len(cat.types) >= 40 and {'flash', 'endcard', 'broll', 'scene', 'cend'} <= cat.fullscreen
    assert cat.accents == {'sticker', 'callout', 'tag'} and cat.default_y()['chip'] == 0.115
    custom = tmp_path / 'catalog.json'
    custom.write_text(json.dumps({'overlays': {'quote': {'kind': 'card', 'y': 0.3, 'sfx': 'pop', 'gain': 0.4,
                                                         'cues': [{'each': 'lines', 'sfx': 'click', 'gain': 0.2}]}}}))
    monkeypatch.setattr(plan, 'CUSTOM', custom)
    load_catalog.cache_clear()
    try:
        cat = load_catalog()
        assert cat.get('quote').y == 0.3 and 'custom' in cat.groups
        assert [s['name'] for s in overlay_sounds({'type': 'quote', 's': 0, 'lines': [{'at': 1}]}, cat)] == ['pop', 'click']
        custom.write_text(json.dumps({'overlays': {'x': {'kind': 'huge'}}}))
        load_catalog.cache_clear()
        with pytest.raises(Exception, match="kind 'huge'"):
            load_catalog()
    finally:
        load_catalog.cache_clear()


def test_checks_catch_what_would_break_or_clash(tmp_path):
    (tmp_path / 'assets' / 'sfx').mkdir(parents=True)
    (tmp_path / 'assets' / 'sfx' / 'pop.wav').write_bytes(b'')
    edit = {'duration': 10, 'overlays': [
        {'type': 'nope', 's': 0, 'e': 1},
        {'type': 'stat', 's': 1, 'e': 4},
        {'type': 'image', 's': 3, 'e': 5, 'src': 'missing.png'},  # same spot as the stat for 1 s
        {'type': 'title', 's': 3, 'e': 5, 'y': 0.6},  # stacked lower: fine
    ], 'sfx': [{'t': 1, 'name': 'pop'}, {'t': 2, 'name': 'boing'}], 'captions': {'y': 0.95}}
    text = '\n'.join(map(str, check(edit, load_catalog(), tmp_path)))
    assert "error: nope (0.0-1.0s): unknown overlay type 'nope'" in text
    assert 'overlaps stat' in text and 'title' not in text.split('overlaps')[0].splitlines()[-1]
    assert 'missing.png not found' in text and 'unknown sound(s) boing' in text
    assert 'captions: y=0.95' in text
    empty = check({'duration': 5, 'overlays': [], 'sfx': []}, load_catalog(), tmp_path / 'nothing')
    assert [str(i) for i in empty] == ['error: assets: sounds and music are not downloaded yet - run: reel assets']


def test_docs_and_renderer_use_the_same_catalogue():
    assert plan.update_docs(check=True), 'docs/COMPONENTS.md is stale - run: reel docs'
    assert [plan.fmt_y(v) for v in (0.2, 0.115, 0.7, None)] == ['.20', '.115', '.70', '-']
    index = (OVERLAYS / 'index.tsx').read_text()
    assert "from './catalog.json'" in index and 'DEFAULTS' in index
