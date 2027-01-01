import pytest

from reelstudio.longform import caption_lines, find, norm, pieces, shift
from reelstudio.studio import ReelError


def W(*specs):
    """("word", s, e, spk) tuples -> words.json rows."""
    return [{'i': i, 'w': w, 's': s, 'e': e, 'spk': spk} for i, (w, s, e, spk) in enumerate(specs)]


def test_find_phrases_in_order():
    toks = [norm(w) for w in 'So what is the size of your tech team? Currently we are ten. What is the size?'.split()]
    assert find(toks, 'what is the size') == 1
    assert find(toks, 'what is the size', after=2) == 13
    assert find(toks, 'tech team?', last=True) == 8
    assert find(toks, 7) == 7
    with pytest.raises(ReelError):
        find(toks, 'system design')


def test_tightening_cuts_long_gaps_and_remaps_times():
    words = W(('a', 10.0, 10.5, 'S'), ('b', 10.6, 11.0, 'S'), ('c', 14.0, 14.5, 'S'))  # 3 s silence before "c"
    s, e = 9.9, 14.7
    kept = pieces(words, s, e, gap=0.7, keep=0.3)
    assert len(kept) == 2
    total = sum(b - a for a, b in kept)
    assert total == pytest.approx((e - s) - (14.0 - 11.0) + 0.3, abs=1e-6)
    assert shift(10.6, s, kept) == pytest.approx(0.7)
    assert shift(14.0, s, kept) == pytest.approx(11.0 + 0.15 - s + 0.15)  # "c" now starts 0.3 s after "b" ends


def test_captions_split_by_speaker_drop_backchannels_and_apply_overrides():
    words = W(('What', 0.0, 0.2, 'I'), ('is', 0.2, 0.3, 'I'), ('your', 0.3, 0.5, 'I'), ('stack?', 0.5, 0.9, 'I'),
              ('Right.', 1.0, 1.2, 'S'),
              ('React', 2.5, 2.9, 'S'), ('and', 2.9, 3.0, 'S'), ('Node', 3.0, 3.3, 'S'), ('matrix.', 3.3, 3.8, 'S'),
              ('Bahut', 5.0, 5.3, 'S'), ('accha', 5.3, 5.6, 'S'), ('tha.', 5.6, 5.9, 'S'))
    edl = [{'label': 'hi', 'w0': 9, 'w1': 11}]
    cfg = {'text_fix': [['matrix', 'metrics']], 'override': {'hi': ['It was great.']}}
    assert caption_lines(words, edl, cfg) == ['0-3 | [I] What is your stack?', '5-8 | [S] React and Node metrics.',
                                              '9-11 | [S] It was great.']


def test_reel_render_refuses_final_renders_inside_agent_runs(monkeypatch, capsys):
    from reelstudio import cli
    monkeypatch.setenv('REEL_AGENT', '1')
    assert cli.main(['render', 'work/anything', '--name', 'x', '--approved']) == 1
    assert 'started by the user' in capsys.readouterr().err
