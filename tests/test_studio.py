import json
import shutil
import subprocess

import pytest

from reelstudio import clone, media, oss, render, studio
from reelstudio.cli import build_parser, main
from reelstudio.studio import EVAL_MARKER, Project, ReelError, load_profile


def test_merge_is_deep_for_dicts_only():
    assert studio.merge({'a': {'x': 1, 'y': 2}, 'l': [1]}, {'a': {'y': 3}, 'l': [2]}) == {'a': {'x': 1, 'y': 3}, 'l': [2]}


def test_profile_defaults_and_overrides(tmp_path):
    neutral = load_profile(tmp_path / 'studio.json')
    assert not neutral.exists and neutral.language == 'en' and neutral.default_style == 'talking-head'
    assert neutral.brand == ('default', {}) and neutral.after_render == ['token-log']
    assert 'NO studio.json YET' in studio.profile_summary(neutral)
    (tmp_path / 'studio.json').write_text(json.dumps({'creator': {'language': 'hi'}, 'brand': {'theme': 'tech', 'accent': '#123456'}}))
    mine = load_profile(tmp_path / 'studio.json')
    assert mine.exists and mine.language == 'hi' and mine.get('captions.case') == 'upper'
    assert mine.brand == ('tech', {'accent': '#123456'})


def test_init_writes_only_given_answers(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, 'PROFILE_FILE', tmp_path / 'studio.json')
    data = studio.init_profile(name='Jane', handle='jane', language='es', accent='#FF00AA', cta='Sigueme')
    assert data == {'creator': {'name': 'Jane', 'handle': '@jane', 'language': 'es'}, 'style': {'cta': 'Sigueme'},
                    'brand': {'accent': '#FF00AA'}}
    with pytest.raises(ReelError, match='already exists'):
        studio.init_profile(name='Again')


def test_projects_resolve_from_anywhere_and_know_eval_mode(tmp_path):
    assert Project(tmp_path / 'eval_x').is_eval  # legacy name prefix
    q = Project(tmp_path / 'normal')
    q.dir.mkdir()
    assert not q.is_eval
    (q.dir / EVAL_MARKER).write_text('{}')
    assert q.is_eval
    with pytest.raises(ReelError, match='no project folder'):
        Project.at('definitely_not_a_project_here')


def test_hooks_run_in_order_and_never_break_a_render(monkeypatch, capsys):
    seen = []
    monkeypatch.setitem(render.HOOKS, 'one', lambda r: seen.append('one'))
    monkeypatch.setitem(render.HOOKS, 'boom', lambda r: 1 / 0)
    monkeypatch.setitem(render.HOOKS, 'two', lambda r: seen.append('two'))
    failed = render.run_hooks(['one', 'boom', 'missing', 'two'], render.Rendered(Project.named('x'), 'x'))
    assert seen == ['one', 'two'] and failed == ['boom', 'missing']
    assert "unknown after_render hook 'missing'" in capsys.readouterr().out


def test_git_commit_hook_commits_only_the_reel(tmp_path, monkeypatch):
    (tmp_path / 'gitconfig').write_text('')
    for k, v in {'GIT_CONFIG_GLOBAL': str(tmp_path / 'gitconfig'), 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_AUTHOR_NAME': 't',
                 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@t'}.items():
        monkeypatch.setenv(k, v)
    repo = tmp_path / 'repo'
    (repo / 'styles').mkdir(parents=True)
    (repo / 'styles' / 'a.json').write_text('{}')
    git = lambda *a: subprocess.run(['git', *a], cwd=repo, check=True, capture_output=True, text=True).stdout  # noqa: E731
    git('init', '-q')
    git('add', '-A')
    git('commit', '-qm', 'init')
    (repo / 'unrelated.txt').write_text('work in progress')
    git('add', 'unrelated.txt')
    (repo / 'examples').mkdir()  # exists, but git knows nothing in it yet
    (repo / 'work' / 'x').mkdir(parents=True)
    (repo / 'work' / 'x' / 'plan.json').write_text('{}')
    monkeypatch.setattr(render, 'ROOT', repo)
    render.git_commit(render.Rendered(Project(repo / 'work' / 'x'), 'x'))
    assert git('show', '--name-only', '--format=%s', 'HEAD').split() == ['reel:', 'x', 'work/x/plan.json']
    assert git('status', '--short').strip() == 'A  unrelated.txt'


def test_clone_names_and_consent_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(clone, 'CREATORS', tmp_path / 'creator')
    monkeypatch.setattr(clone, 'VOICES', tmp_path / 'voice')
    with pytest.raises(ReelError, match='lowercase'):
        clone.Clone('Jane Doe')
    c = clone.Clone('jane')
    with pytest.raises(ReelError, match='no consent recorded'):
        c.require_consent()
    with pytest.raises(ReelError, match='full sentence'):
        clone.init_clone('jane', 'ok')
    clone.init_clone('jane', 'I, Jane Doe, consent to cloning my own voice and face for my reels')
    c.require_consent()
    assert [s.name for s in clone.steps(c) if s.done] == ['consent']
    assert clone.status_report(c).splitlines()[-1] == 'next: reel clone add jane <your videos or recordings>'


def test_clone_footage_is_normalised_to_the_face_frame(tmp_path, monkeypatch):
    monkeypatch.setattr(clone, 'CREATORS', tmp_path / 'creator')
    monkeypatch.setattr(clone, 'separate_vocals', lambda wav, out: out.parent.mkdir(parents=True) or shutil.copyfile(wav, out))
    clone.init_clone('jane', 'I, Jane Doe, consent to cloning my own voice and face for my reels')
    src = tmp_path / 'landscape.mp4'
    media.ffmpeg('-f', 'lavfi', '-i', 'testsrc=size=1280x720:rate=25:duration=1', '-f', 'lavfi', '-i', 'sine=duration=1',
                 '-shortest', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', src)
    clone.add_footage(clone.Clone('jane'), [str(src)])
    assert media.video_size(tmp_path / 'creator' / 'jane' / 'raw' / 'landscape.mp4') == (clone.SRC_W, clone.SRC_H)


def test_export_never_deletes_the_studio_or_a_folder_it_did_not_make(tmp_path, monkeypatch):
    monkeypatch.setattr(oss, 'ROOT', (tmp_path / 'studio').resolve())
    with pytest.raises(ReelError, match='outside this studio'):
        oss.export(tmp_path, 'https://example.com/repo', force=True)  # a folder that contains the studio
    other = tmp_path / 'other'
    other.mkdir()
    (other / 'keep.txt').write_text('mine')
    with pytest.raises(ReelError, match='not a previous export'):
        oss.export(other, 'https://example.com/repo', force=True)
    assert (other / 'keep.txt').exists()


@pytest.mark.parametrize('path, public', [
    ('reelstudio/cli.py', True), ('edited/tech-talking-head.mp4', True), ('styles/talking-head.json', True),
    ('styles/faceless.json', True), ('styles/tech-talking-head.json', False), ('examples/a.mp4', False),
    ('assets/fonts/Inter.ttf', True), ('assets/manifest.json', True), ('assets/sfx/pop.wav', False),
    ('assets/voice/me/ref.wav', False), ('samples/x.mp4', False), ('work/p/plan.json', False),
    ('logs/token_usage.csv', False), ('evals/runs/r/run.json', False), ('evals/config.json', True), ('studio.json', False),
])
def test_public_export_rules(path, public):
    assert oss.is_public(path) is public


def test_every_command_has_help_and_errors_have_no_traceback(capsys):
    commands = build_parser()._subparsers._group_actions[0].choices
    assert all(sub.format_help() for sub in commands.values())
    assert {'start', 'storyboard', 'render', 'clone', 'voice', 'eval', 'doctor', 'init', 'oss'} <= set(commands)
    assert main(['storyboard', 'definitely_not_a_project_here']) == 1
    assert capsys.readouterr().err.startswith('error: no project folder')
