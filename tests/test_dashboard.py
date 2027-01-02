import http.client
import json
import plistlib
import threading
import time
from pathlib import Path

import pytest
from PIL import Image

from reelstudio import studio as studio_mod
from reelstudio.cli import main
from reelstudio.dashboard import agent, checks, comments, designer, links, reels, scheduler, server, service, thumbnails, views, youtube
from reelstudio.dashboard import db as dbm
from reelstudio.studio import ReelError, load_profile

GOOD_DESC = 'I recorded my real interview and graded every answer, so you can skip my mistakes in yours.\nMore below.'
GOOD_CHAPTERS = '0:00 Cold open\n0:45 The question\n3:10 My answer, graded'


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('REEL_HOME', str(tmp_path / 'home'))
    return dbm.DB()


@pytest.fixture
def studio(tmp_path, monkeypatch):
    """A fake studio root with output/ and work/ for the modules that resolve files."""
    root = tmp_path / 'studio'
    (root / 'output').mkdir(parents=True)
    (root / 'work').mkdir()
    for mod in (server, checks, youtube, thumbnails):
        monkeypatch.setattr(mod, 'ROOT', root)
    monkeypatch.setattr(server, 'OUTPUT', root / 'output')
    monkeypatch.setattr(server, 'WORK', root / 'work')
    monkeypatch.setattr(reels, 'WORK', root / 'work')
    return root


def png(path, size=(1280, 720)):
    Image.new('RGB', size, (20, 20, 20)).save(path)
    return path


def ready_item(db, root, platform='youtube_long'):
    """An item whose target passes every required check."""
    (root / 'output' / 'v.mp4').write_bytes(b'\0' * 1000)
    iid = db.add_item('Replay', targets=[{'platform': platform, 'file': 'output/v.mp4'}])
    tid = db.item(iid)['targets'][0]['id']
    db.save_package(tid, title='I graded my own interview', description=GOOD_DESC + '\nhttps://youtu.be/abcdefgh',
                    chapters=GOOD_CHAPTERS, tags='interview, pm')
    th = db.add_thumbnail(iid, png(root / 'thumb.png'), at=3, text='Graded every answer', stamp='C')
    db.choose_thumbnail(th)
    for k in ('consent', 'facts', 'captions', 'end_screen', 'title_promise'):
        db.set_check(iid, k, True)
    return iid, tid


# --- store ---------------------------------------------------------------------------------------------------------

def test_items_targets_and_status_rules(db):
    iid = db.add_item('Interview Replay #01', idea='graded', targets=['youtube_long', {'platform': 'instagram_reel', 'account': '@x'}])
    it = db.item(iid)
    assert [t['platform'] for t in it['targets']] == ['youtube_long', 'instagram_reel'] and it['outputs'] == []
    yt, ig = (t['id'] for t in it['targets'])
    assert db.set_status(yt, 'Editing')['status'] == 'Editing'
    with pytest.raises(ReelError, match='unknown status'):
        db.set_status(yt, 'Done')
    with pytest.raises(ReelError, match='needs the published URL'):
        db.set_status(ig, 'Published')
    with pytest.raises(ReelError, match='Scheduled needs'):
        db.set_status(yt, 'Scheduled')
    with pytest.raises(ReelError, match='unknown field'):
        db.add_item('x', secret=1)
    t = db.mark_published(ig, 'https://www.instagram.com/reel/abc/')
    assert t['status'] == 'Published' and t['published_at']
    db.mark_published(ig, 'https://www.instagram.com/reel/abc/')  # again: the post-publish tasks are not duplicated
    assert sorted(x['kind'] for x in db.tasks()) == ['post-publish'] * 3
    assert db.update_item(iid, pillar='Real interviews')['pillar'] == 'Real interviews'
    db.delete_item(iid)
    assert db.items() == [] and db.q('SELECT * FROM targets') == []


def test_settings_defaults_and_validation(db):
    s = db.settings()
    assert '@liveinterviewswithsachin' in s['instagram_accounts'] and s['agent_command'][0] == 'copilot'
    db.save_settings({'cadence': {'youtube_short': 3}})
    assert db.settings()['cadence'] == {'youtube_long': 1, 'youtube_short': 3, 'instagram_reel': 5}
    with pytest.raises(ReelError, match='placeholder'):
        db.save_settings({'agent_command': ['copilot', '-p']})


def test_import_work_projects(db, tmp_path):
    work, out = tmp_path / 'w', tmp_path / 'o'
    (work / 'interview_replay_01').mkdir(parents=True)
    out.mkdir()
    (work / 'interview_replay_01' / 'plan.json').write_text(json.dumps({
        'width': 1920, 'height': 1080,
        'meta': {'title': 'I recorded my interview', 'notes': 'Blueprint: work/yt_growth_2027/bp.md. more'}}))
    (work / 'hr_call').mkdir()
    (work / 'hr_call' / 'plan.json').write_text(json.dumps({'meta': {'handle': '@liveinterviewswithsachin'}}))
    (work / 'hr_call' / 'storyboard.jpg').write_bytes(b'x')
    (work / 'eval_x').mkdir()
    (work / 'eval_x' / 'plan.json').write_text('{}')
    ids = dbm.import_projects(db, work, out)
    assert len(ids) == 2 and dbm.import_projects(db, work, out) == []
    replay = next(db.item(i) for i in ids if db.item(i)['project'] == 'work/interview_replay_01')
    assert replay['title'] == 'Interview Replay #01' and replay['blueprint'] == 'work/yt_growth_2027/bp.md'
    t = replay['targets'][0]
    assert (t['platform'], t['status'], t['file']) == ('youtube_long', 'Editing', 'output/interview-replay-01.mp4')
    assert db.package(t['id'])['title'] == 'I recorded my interview'
    call = next(db.item(i) for i in ids if db.item(i)['project'] == 'work/hr_call')
    assert {(t['platform'], t['account'], t['status']) for t in call['targets']} == {
        ('instagram_reel', '@liveinterviewswithsachin', 'Storyboard'), ('youtube_short', '', 'Storyboard')}


# --- checks --------------------------------------------------------------------------------------------------------

def test_single_checks_edges(tmp_path):
    assert checks.title_check('x' * 60)[0] and not checks.title_check('x' * 61)[0] and not checks.title_check(' ')[0]
    assert checks.chapters_check(GOOD_CHAPTERS)[0]
    assert not checks.chapters_check('0:05 a\n1:00 b\n2:00 c')[0]  # not from 0:00
    assert not checks.chapters_check('0:00 a\n1:00 b')[0]  # too few
    assert not checks.chapters_check('0:00 a\n0:05 b\n1:00 c')[0]  # 5 s chapter
    assert not checks.chapters_check(GOOD_CHAPTERS, duration=195)[0]  # the last one ends after 5 s
    assert checks.hook_check(GOOD_DESC)[0]
    assert not checks.hook_check('https://youtu.be/x ' + GOOD_DESC)[0] and not checks.hook_check('Hi!')[0]
    assert checks.thumbnail_file_check(png(tmp_path / 'a.png'))[0]
    assert not checks.thumbnail_file_check(png(tmp_path / 'b.png', (1280, 719)))[0]
    assert checks.thumbnail_words_check('Graded *every* answer')[0] and not checks.thumbnail_words_check('one two three four five')[0]
    assert checks.full_description({'description': 'Hook.', 'chapters': '0:00 a'}) == 'Hook.\n\n0:00 a'


def test_target_checks_block_until_everything_passes(db, studio):
    iid, tid = ready_item(db, studio)
    assert checks.blocking(checks.target_checks(db, tid)) == []
    db.set_check(iid, 'consent', False)
    db.save_package(tid, title='x' * 61)
    assert {c.id for c in checks.blocking(checks.target_checks(db, tid))} == {'consent', 'title'}
    db.set_check(iid, 'title_promise', False)  # a warning, never blocking
    assert 'title_promise' not in {c.id for c in checks.blocking(checks.target_checks(db, tid))}
    db.set_check(iid, 'consent', True)
    short = db.add_target(iid, 'youtube_short')
    db.save_package(short, title='Short', description='A short cut of the replay with the best answer in it. Watch it.')
    assert [c.id for c in checks.blocking(checks.target_checks(db, short))] == ['shorts_link']


def test_items_check_cli_exit_code(db, studio, capsys):
    iid, tid = ready_item(db, studio)
    assert main(['items', 'check', str(iid), '--platform', 'youtube_long']) == 0
    db.set_check(iid, 'facts', False)
    assert main(['items', 'check', str(iid)]) == 1
    out = capsys.readouterr().out
    assert 'FAIL  Facts, numbers and names checked' in out and 'PASS  Title' in out and 'blocked' in out


# --- the server: media traversal, CSRF, host --------------------------------------------------------------------------

@pytest.fixture
def live(db, studio):
    httpd = server.make_server(db, port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def req(httpd, method, path, body=None, headers=None):
    c = http.client.HTTPConnection('127.0.0.1', httpd.app.port, timeout=10)
    h = dict(headers or {})
    data = json.dumps(body).encode() if body is not None else None
    if data:
        h['Content-Type'] = 'application/json'
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    out = r.status, dict(r.getheaders()), r.read()
    c.close()
    return out


def test_media_route_rejects_traversal(live, studio, tmp_path):
    (studio / 'output' / 'ok.mp4').write_bytes(b'0123456789')
    (tmp_path / 'secret.mp4').write_bytes(b'secret')
    (studio / 'work' / 'link.mp4').symlink_to(tmp_path / 'secret.mp4')
    for bad in ('../secret.mp4', 'output/../../secret.mp4', str(tmp_path / 'secret.mp4'), 'work/link.mp4',
                'output/%2e%2e/%2e%2e/secret.mp4', 'output/ok.mp4%00.txt'):
        assert server.safe_media_path(bad) is None
        assert req(live, 'GET', '/media?path=' + bad)[0] == 404
    status, _, body = req(live, 'GET', '/media?path=output/ok.mp4')
    assert status == 200 and body == b'0123456789'
    status, headers, body = req(live, 'GET', '/media?path=output/ok.mp4', headers={'Range': 'bytes=2-4'})
    assert status == 206 and body == b'234' and headers['Content-Range'] == 'bytes 2-4/10'


def test_state_changes_need_the_csrf_header_and_same_origin(live, db):
    origin = f'http://127.0.0.1:{live.app.port}'
    make = '/api/ideas/make'
    assert req(live, 'POST', make, {'title': 'A'})[0] == 403
    assert req(live, 'POST', make, {'title': 'A'}, {'X-Reel': '1', 'Origin': 'https://evil.example'})[0] == 403
    assert req(live, 'POST', make, {'title': 'A'}, {'X-Reel': '1', 'Sec-Fetch-Site': 'cross-site'})[0] == 403
    assert req(live, 'PUT', '/api/autopilot', {'on': False})[0] == 403 and db.autopilot()
    assert req(live, 'GET', '/api/state', headers={'Host': 'evil.example:80'})[0] == 403  # DNS rebinding
    assert db.items() == []
    status, _, body = req(live, 'POST', make, {'title': 'A', 'why': 'b'}, {'X-Reel': '1', 'Origin': origin})
    assert status == 200 and json.loads(body)['title'] == 'A'
    status, _, body = req(live, 'GET', '/')
    assert status == 200 and b'The Boring Content Studio' in body and b'Autopilot' in body
    assert req(live, 'POST', make, {'title': ''}, {'X-Reel': '1'})[0] == 400
    assert req(live, 'PUT', '/api/autopilot', {'on': False}, {'X-Reel': '1'})[0] == 200 and not db.autopilot()


# --- YouTube ---------------------------------------------------------------------------------------------------------

def test_youtube_upload_schedule_and_thumbnail_requests(tmp_path):
    video = tmp_path / 'v.mp4'
    video.write_bytes(b'x' * 300)
    fake = (youtube.FakeTransport()
            .add('POST https://www.googleapis.com/upload/youtube/v3/videos', headers={'location': 'https://up/session1'})
            .add('PUT https://up/session1', 308, b'', {'range': 'bytes=0-99'})
            .add('PUT https://up/session1', 200, {'id': 'vid123'})
            .add('thumbnails/set', 200, {'items': []}))
    used = []
    yt = youtube.YouTube(fake, token=lambda: 'TOKEN', on_quota=used.append)
    at = youtube.schedule_time('2030-01-05T18:00:00+05:30')
    assert at == '2030-01-05T12:30:00.000Z'
    res = yt.send_file(yt.start_upload(video, youtube.video_resource(title='T', description='D', tags=['a'], privacy='public',
                                                                       publish_at=at)), video, chunk=100)
    assert res == {'id': 'vid123'}
    init, first, second = fake.calls[:3]
    assert 'uploadType=resumable' in init['url'] and 'part=snippet%2Cstatus' in init['url']
    assert init['headers']['X-Upload-Content-Length'] == '300' and init['headers']['Authorization'] == 'Bearer TOKEN'
    meta = json.loads(init['body'])
    assert meta['status'] == {'privacyStatus': 'private', 'publishAt': at, 'selfDeclaredMadeForKids': False}
    assert first['headers']['Content-Range'] == 'bytes 0-99/300' and second['headers']['Content-Range'] == 'bytes 100-199/300'
    thumb = png(tmp_path / 't.png')
    yt.set_thumbnail('vid123', thumb)
    last = fake.calls[-1]
    assert last['url'].endswith('/thumbnails/set?videoId=vid123') and last['headers']['Content-Type'] == 'image/png'
    assert last['body'] == thumb.read_bytes() and used == [1600, 50]
    with pytest.raises(ReelError, match='future'):
        youtube.schedule_time('2001-01-01T00:00')


def test_publish_is_gated_then_uploads_and_schedules(db, studio, monkeypatch):
    iid, tid = ready_item(db, studio)
    fake = (youtube.FakeTransport()
            .add('POST https://www.googleapis.com/upload/youtube/v3/videos', headers={'location': 'https://up/s'})
            .add('PUT https://up/s', 200, {'id': 'vid9'})
            .add('thumbnails/set', 200, {}))
    yt = youtube.YouTube(fake, token=lambda: 'T', on_quota=db.add_quota)
    with pytest.raises(ReelError, match='confirmation'):
        youtube.publish(db, yt, tid, confirm=False)
    db.set_check(iid, 'consent', False)
    with pytest.raises(ReelError, match='blocked'):
        youtube.publish(db, yt, tid, confirm=True)
    assert fake.calls == []
    db.set_check(iid, 'consent', True)
    t = youtube.publish(db, yt, tid, confirm=True, schedule='2030-06-01T10:00+00:00', log=lambda s: None)
    assert (t['status'], t['external_id'], t['scheduled_at']) == ('Scheduled', 'vid9', '2030-06-01T10:00:00.000Z')
    assert db.quota_used() == 1650
    with pytest.raises(ReelError, match='already uploaded'):
        youtube.publish(db, yt, tid, confirm=True)


def test_oauth_pkce_url_and_private_token_files(db):
    youtube.save_client(json.dumps({'installed': {'client_id': 'cid', 'client_secret': 'sec'}}))
    assert oct(youtube.client_path().stat().st_mode & 0o777) == '0o600'
    verifier, challenge = youtube.pkce()
    url = youtube.auth_url(youtube.load_client(), 'http://127.0.0.1:4750/oauth/callback', 'st', challenge)
    assert 'code_challenge_method=S256' in url and 'yt-analytics.readonly' in url and 'access_type=offline' in url
    fake = youtube.FakeTransport().add('POST https://oauth2.googleapis.com/token', 200,
                                       {'access_token': 'a1', 'refresh_token': 'r1', 'expires_in': 3600})
    youtube.OAuth(fake).exchange('code', verifier, 'http://127.0.0.1:4750/oauth/callback')
    assert f'code_verifier={verifier}' in fake.calls[0]['body'].decode()
    assert youtube.connected() and oct(youtube.token_path().stat().st_mode & 0o777) == '0o600'
    with pytest.raises(ReelError, match='Desktop app'):
        youtube.parse_client(json.dumps({'web': {'client_id': 'x', 'client_secret': 'y'}}))


def test_retention_drops_carry_the_transcript_line():
    curve = [[0.0, 1.0], [0.1, 0.8], [0.2, 0.78], [0.3, 0.5], [0.4, 0.49]]
    words = [{'w': 'and', 's': 28.0}, {'w': 'then', 's': 29.0}, {'w': 'boom', 's': 30.5}, {'w': 'later', 's': 80.0}]
    drops = youtube.retention_drops(curve, 100, words, n=1)
    assert drops == [{'ratio': 0.3, 'drop': 0.28, 't': 30.0, 'line': 'and then boom'}]


# --- agent runner: job -> draft -> approve -> applied -------------------------------------------------------------------

def test_agent_job_lifecycle_with_a_fake_cli(db):
    iid = db.add_item('Replay', targets=['youtube_long'])
    tid = db.item(iid)['targets'][0]['id']
    seen = {}

    def fake(cmd, cwd, on_output, timeout):
        seen['cmd'] = cmd
        on_output('Rationale: curiosity gap.\n', 'out')
        on_output('```json\n{"titles": [{"text": "I graded my own interview", "score": 9}], "description": "Hook",'
                  ' "chapters": [{"t": "0:00", "title": "Intro"}], "tags": ["pm"]}\n```\n', 'out')
        on_output('some warning\n', 'err')
        return 0

    runner = agent.AgentRunner(db, runner=fake)
    job = runner.submit('package', 'PROMPT', item_id=iid, target_id=tid, start=False)
    assert db.job(job)['status'] == 'queued'
    j = runner.run(job)
    assert seen['cmd'][:5] == ['env', 'REEL_AGENT=1', 'copilot', '-p', 'PROMPT']
    assert j['status'] == 'draft' and '[stderr] some warning' in j['log']
    assert db.package(tid)['title'] == ''  # nothing applied before approval
    agent.approve(db, job)
    p = db.package(tid)
    assert (p['title'], p['chapters'], p['tags']) == ('I graded my own interview', '0:00 Intro', ['pm'])
    assert db.job(job)['status'] == 'applied'
    with pytest.raises(ReelError, match='only drafts'):
        agent.approve(db, job)
    bad = agent.AgentRunner(db, runner=lambda *a: 1).submit('package', 'P', target_id=tid, start=False)
    assert agent.AgentRunner(db, runner=lambda *a: 1).run(bad)['status'] == 'failed'


def test_agent_command_template_is_portable():
    assert agent.build_command(['claude', '-p', '{prompt}', '--cwd', '{root}'], 'hi', root='/s') == ['claude', '-p', 'hi', '--cwd', '/s']
    with pytest.raises(ReelError):
        agent.build_command(['codex', 'exec'], 'hi')


# --- thumbnails, scheduler, service ---------------------------------------------------------------------------------

def test_thumbnail_props_commands_and_render_flow(db, studio):
    with pytest.raises(ReelError, match='1-4 words'):
        thumbnails.build_props(None, 'one two three four five')
    assert thumbnails.still_cmd('p.json', 'o.png')[:5] == ['npx', 'remotion', 'still', 'src/index.ts', 'Thumbnail']
    assert '-ss' in thumbnails.frame_cmd('v.mp4', 12.5, 'f.jpg') and '12.50' in thumbnails.frame_cmd('v.mp4', 12.5, 'f.jpg')
    (studio / 'output' / 'v.mp4').write_bytes(b'x')
    iid = db.add_item('Replay', outputs=['output/v.mp4'])
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        if cmd[0] == 'ffmpeg':
            Image.new('RGB', (1920, 1080)).save(cmd[-1], 'JPEG')
        else:
            props = json.loads(open(cmd[6].split('=', 1)[1]).read())
            assert props['image'].startswith('data:image/jpeg;base64,') and props['stamp'] == 'C'
            png(cmd[5])

    th = thumbnails.make_thumbnail(db, iid, at=3, text='Graded *every* answer', stamp='C', run=fake_run)
    assert (th['width'], th['height'], th['text']) == (1280, 720, 'Graded *every* answer') and len(calls) == 2
    assert not list((thumbnails.home() / 'thumbnails' / str(iid)).glob('*.json'))  # temp props cleaned up


def test_reminders_ctr_and_storyboard(db):
    iid = db.add_item('Replay', targets=['youtube_long'])
    tid = db.item(iid)['targets'][0]['id']
    now = time.time()
    db.mark_published(tid, 'https://youtu.be/v1', published_at=now - 50 * 3600, external_id='v1')
    db.upsert_video('v1', {'title': 'Replay', 'ctr': 0.021, 'views': 10, 'published': '2020-01-01T00:00:00Z'})
    sb = db.add_item('Call', targets=[{'platform': 'instagram_reel', 'status': 'Storyboard'}])
    assert len(scheduler.reminders(db, now)) == 2 and scheduler.reminders(db, now) == []
    titles = [t['title'] for t in db.tasks() if t['kind'] == 'reminder']
    assert any('CTR 2.1%' in t for t in titles) and any('Storyboard waiting' in t for t in titles)
    db.set_status(db.item(sb)['targets'][0]['id'], 'Rendered')
    scheduler.reminders(db, now)
    assert not any('Storyboard waiting' in t['title'] for t in db.tasks())


def test_launchd_plist_and_systemd_unit(db, tmp_path):
    text = service.launchd_plist(4750, python='/s/.venv/bin/python', root=tmp_path, logs=tmp_path / 'logs')
    p = plistlib.loads(text.encode())
    assert p['Label'] == 'com.reelstudio.dashboard' and p['KeepAlive'] is True and p['RunAtLoad'] is True
    assert p['ProgramArguments'] == ['/s/.venv/bin/python', '-m', 'reelstudio', 'dashboard', '--port', '4750', '--no-open']
    assert p['WorkingDirectory'] == str(tmp_path) and p['StandardErrorPath'] == str(tmp_path / 'logs' / 'dashboard.err.log')
    assert p['EnvironmentVariables']['PATH'].startswith('/s/.venv/bin:')
    unit = service.systemd_unit(4750, python='/s/.venv/bin/python', root=tmp_path, logs=tmp_path / 'logs')
    assert 'ExecStart=/s/.venv/bin/python -m reelstudio dashboard --port 4750 --no-open' in unit and 'Restart=always' in unit


# --- v2: autopilot, comments, Instagram reels, uploads ------------------------------------------------------------------

class FakeActions:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a: self.calls.append((name, *a))


def test_autopilot_gates_every_background_task(db):
    sunday = time.mktime((2027, 1, 3, 12, 0, 0, 0, 0, -1))  # a Sunday
    rid = db.add_reel('work/ig_x', 'work/ig_x/raw/a.mp4')
    db.x('UPDATE reels SET created_at = ? WHERE id = ?', [sunday - 3600, rid])
    acts = FakeActions()
    sch = scheduler.Scheduler(db, acts, connected=lambda: True)
    db.save_settings({'autopilot': False})
    assert sch.tick(sunday) == [] and acts.calls == []
    db.save_settings({'autopilot': True})
    assert sch.tick(sunday)[:2] == ['sync', 'weekly']
    assert [c[0] for c in acts.calls] == ['sync', 'weekly_review', 'refresh_ideas', 'start_reel'] and acts.calls[-1] == ('start_reel', rid)
    acts.calls.clear()
    db.x("UPDATE reels SET status = 'queued'")
    assert sch.tick(sunday + 60) == [] and acts.calls == []  # synced, reviewed and started already


@pytest.mark.parametrize('text, rule', [
    ('Thank you so much, this helped a lot 🙏', 'simple'),
    ('Great video bhai 🔥', 'simple'),
    ('Nice', 'simple'),
    ('Thanks! What mic do you use?', 'no'),  # a question
    ('Great video, more at https://spam.example', 'no'),
    ('Loved it, see my channel www.mine.com', 'no'),
    ('@rahul look at this, amazing', 'no'),
    ('Great video but the audio is bad', 'no'),
    ('This is fake and misleading', 'no'),
    ('Awesome! subscribe to my channel for giveaway', 'no'),
    ('thanks ' * 21, 'no'),  # too long
    ('Interesting take on hiring', 'maybe'),  # no praise word: the agent decides
])
def test_simple_comment_rules(text, rule):
    assert comments.classify(text)[0] == rule


def test_simple_replies_auto_post_only_with_autopilot_and_are_logged(db):
    for cid, text in (('c1', 'Thank you, super helpful!'), ('c2', 'How did you prepare for the case round?'),
                      ('c3', 'Interesting take'), ('c4', 'Interesting again')):
        db.upsert_comment({'id': cid, 'video_id': 'v', 'text': text, 'published_at': '2027-01-01T00:00:00Z'})
    job = {'result': {'replies': [{'id': 'c1', 'reply': 'Thanks!', 'simple': True},
                                  {'id': 'c2', 'reply': 'Mock cases daily.', 'simple': True},  # the agent is wrong: rules win
                                  {'id': 'c3', 'reply': 'Glad!', 'simple': True},
                                  {'id': 'c4', 'reply': 'Glad!', 'simple': False}]}}
    posted = []

    def post(cid, text):
        posted.append(cid)
        return f'r-{cid}'

    db.save_settings({'autopilot': False})
    assert comments.apply_drafts(db, job, post, log=lambda s: None) == {'drafted': 4, 'auto_posted': 0}
    assert posted == [] and {c['status'] for c in db.comments()} == {'draft'}
    db.save_settings({'autopilot': True})
    db.x("UPDATE comments SET status = 'new'")
    assert comments.apply_drafts(db, job, post, log=lambda s: None)['auto_posted'] == 2
    assert posted == ['c1', 'c3']
    c1 = db.comment('c1')
    assert (c1['status'], c1['auto'], c1['reply_id'], c1['note']) == ('posted', 1, 'r-c1', 'auto-replied')
    assert db.comment('c2')['status'] == 'draft' and db.comment('c4')['status'] == 'draft'
    fake = youtube.FakeTransport().add('DELETE https://www.googleapis.com/youtube/v3/comments', 204, b'')
    comments.undo(db, youtube.YouTube(fake, token=lambda: 'T'), 'c1')
    assert 'id=r-c1' in fake.calls[0]['url'] and db.comment('c1')['status'] == 'draft'
    db.save_settings({'comment_replies': 'draft'})
    db.x("UPDATE comments SET status = 'new'")
    assert comments.apply_drafts(db, job, post, log=lambda s: None)['auto_posted'] == 0


def test_video_update_and_comment_reply_requests():
    fake = (youtube.FakeTransport()
            .add('GET https://www.googleapis.com/youtube/v3/videos', 200,
                 {'items': [{'snippet': {'title': 'Old', 'description': 'D', 'categoryId': '27', 'tags': ['a']}}]})
            .add('PUT https://www.googleapis.com/youtube/v3/videos', 200, {'id': 'v1'})
            .add('POST https://www.googleapis.com/youtube/v3/comments', 200, {'id': 'reply1'}))
    used = []
    yt = youtube.YouTube(fake, token=lambda: 'T', on_quota=used.append)
    yt.update_video('v1', title='New title')
    put = fake.calls[1]
    assert 'part=snippet' in put['url'] and json.loads(put['body']) == {
        'id': 'v1', 'snippet': {'title': 'New title', 'description': 'D', 'tags': ['a'], 'categoryId': '27'}}
    assert yt.reply('c9', 'Thanks!') == 'reply1'
    assert json.loads(fake.calls[2]['body']) == {'snippet': {'parentId': 'c9', 'textOriginal': 'Thanks!'}}
    assert used == [1, 50, 50]


class FakeStudio:
    """Stands in for `reel start/samples/storyboard/render` and the agent CLI: writes the files they would."""

    def __init__(self, root, agent_writes=True):
        self.root, self.agent_writes, self.calls = root, agent_writes, []

    def __call__(self, cmd, cwd, on_output, timeout):
        self.calls.append(cmd)
        if cmd[0] == 'copilot':
            proj = next(c for c in cmd if c.startswith('write(') and '/work/' in c)[6:-4]
            if self.agent_writes:
                (Path(proj) / 'plan.json').write_text('{}')
                (Path(proj) / 'captions.txt').write_text(f'0-3 | round {len(self.calls)}')
            on_output('Used the default look.\n', 'out')
            return 0
        sub = cmd[3]
        if sub == 'start':
            d = self.root / 'work' / cmd[cmd.index('--name') + 1]
            (d / 'video.mp4').write_bytes(b'v')
            (d / 'words.txt').write_text('0 hi')
        elif sub == 'samples':
            on_output('samples/instagram-someone-123.mp4  12.0s 1080x1920\n', 'out')
        elif sub == 'storyboard':
            (self.root / cmd[4] / 'storyboard.jpg').write_bytes(b'jpg')
            on_output('0.0-3.0 title card\n', 'out')
        elif sub == 'render':
            (self.root / 'output' / f'{cmd[cmd.index("--name") + 1]}.mp4').write_bytes(b'mp4')
        return 0


class StubAgent:
    def __init__(self):
        self.jobs = []

    def submit(self, kind, prompt, **kw):
        self.jobs.append((kind, kw))
        return len(self.jobs)


def test_instagram_reel_canvas_change_loop_then_render_and_short(db, studio):
    fake, stub = FakeStudio(studio), StubAgent()
    worker = reels.ReelWorker(db, runner=fake, agent=stub, root=studio)
    r, dest = reels.new_reel(db, 'My Clip.MOV', work=studio / 'work', today=reels.date(2027, 1, 2))
    assert r['project'] == 'work/ig_20270102_my_clip' and dest == studio / 'work/ig_20270102_my_clip/raw/my_clip.mov'
    dest.write_bytes(b'raw')
    db.update_reel(r['id'], reference='https://www.instagram.com/reel/abc/', idea='hook on the salary', account='@theboringfounder')
    worker.enqueue(r['id'], 'edit', start=False)
    other, _ = reels.new_reel(db, 'b.mp4', work=studio / 'work')
    worker.enqueue(other['id'], 'edit', start=False)
    assert worker.position(r['id']) == 1 and worker.position(other['id']) == 2
    assert reels.view(db, db.reel(other['id']), worker)['status_words'] == 'Working… (#2 in line)'
    worker.run_next()
    r = db.reel(r['id'])
    assert (r['status'], r['sample'], len(r['rounds'])) == ('canvas', 'instagram-someone-123', 1)
    agent_cmd = next(c for c in fake.calls if c[0] == 'copilot')
    assert f'write({studio}/work/ig_20270102_my_clip/**)' in agent_cmd and 'shell(git push)' in agent_cmd
    assert 'samples/instagram-someone-123.mp4' in agent_cmd[2] and 'hook on the salary' in agent_cmd[2]
    assert r['rounds'][0]['timeline'] == '0.0-3.0 title card' and (studio / r['project'] / 'canvas/1/storyboard.jpg').exists()
    with pytest.raises(ReelError, match='already'):
        worker.enqueue(other['id'], 'edit', start=False)
    worker.run_next()  # the other reel
    worker.enqueue(r['id'], 'change', 'bigger captions', start=False)
    worker.run_next()
    r = db.reel(r['id'])
    assert r['status'] == 'canvas' and [x['request'] for x in r['rounds']] == ['', 'bigger captions']
    assert 'bigger captions' in [c for c in fake.calls if c[0] == 'copilot'][-1][2]
    worker.enqueue(r['id'], 'render', start=False)
    worker.run_next()
    r = db.reel(r['id'])
    assert (r['status'], r['output']) == ('ready', 'output/ig-20270102-my-clip.mp4')
    assert [c for c in fake.calls if c[3:4] == ['render']][0][-1] == '--approved'
    it = db.item(r['item_id'])
    assert {(t['platform'], t['file']) for t in it['targets']} == {('instagram_reel', r['output']), ('youtube_short', r['output'])}
    assert stub.jobs[0][0] == 'package' and all(not t['external_id'] for t in it['targets'])  # drafted, never uploaded
    r = reels.mark_posted(db, r['id'], 'https://www.instagram.com/reel/xyz/')
    ig = next(t for t in db.item(r['item_id'])['targets'] if t['platform'] == 'instagram_reel')
    assert r['status'] == 'posted' and ig['status'] == 'Published'


def test_instagram_reel_fails_cleanly_when_the_agent_writes_nothing(db, studio):
    worker = reels.ReelWorker(db, runner=FakeStudio(studio, agent_writes=False), root=studio)
    r, dest = reels.new_reel(db, 'a.mp4', work=studio / 'work')
    dest.write_bytes(b'raw')
    worker.enqueue(r['id'], 'edit', start=False)
    worker.run_next()
    r = db.reel(r['id'])
    assert r['status'] == 'failed' and 'plan.json' in r['error'] and r['action'] == 'edit'


class Trickle:
    def __init__(self, data, short=False):
        self.data, self.pos, self.max_read, self.short = data, 0, 0, short

    def read(self, n):
        self.max_read = max(self.max_read, n)
        if self.short and self.pos > len(self.data) // 2:
            return b''
        out = self.data[self.pos:self.pos + n]
        self.pos += len(out)
        return out


def test_upload_is_streamed_to_disk_in_chunks(tmp_path):
    data = bytes(range(256)) * 4000  # ~1 MB
    src = Trickle(data)
    reels.save_stream(src, len(data), tmp_path / 'a.mov', chunk=64 * 1024)
    assert (tmp_path / 'a.mov').read_bytes() == data and src.max_read == 64 * 1024
    with pytest.raises(ReelError, match='stopped'):
        reels.save_stream(Trickle(data, short=True), len(data), tmp_path / 'b.mov', chunk=64 * 1024)
    assert sorted(p.name for p in tmp_path.iterdir()) == ['a.mov']  # no partial file left


def test_upload_endpoint_creates_a_reel(live, db, studio):
    assert req(live, 'POST', '/api/instagram/upload?name=clip.mp4', None)[0] == 403
    c = http.client.HTTPConnection('127.0.0.1', live.app.port, timeout=10)
    c.request('POST', '/api/instagram/upload?name=My%20Take.mp4', body=b'x' * 5000, headers={'X-Reel': '1'})
    r = c.getresponse()
    reel = json.loads(r.read())
    assert r.status == 200 and reel['status_words'] == 'Add details' and reel['raw_name'] == 'my_take.mp4'
    assert (studio / reel['raw']).stat().st_size == 5000
    c.request('POST', '/api/instagram/upload?name=notes.txt', body=b'x', headers={'X-Reel': '1'})
    assert c.getresponse().status == 400 and len(db.reels()) == 1


# --- round 3: welcome screen, YouTube without a connection, settings sections -------------------------------------------

@pytest.fixture
def profile_file(tmp_path, monkeypatch):
    path = tmp_path / 'studio.json'
    monkeypatch.setattr(studio_mod, 'PROFILE_FILE', path)
    return path


@pytest.fixture
def quiet_live(db, studio):
    """A server whose agent runner is a fake (the Ideas button must never start the real CLI in tests)."""
    prompts = []

    def fake(cmd, cwd, on_output, timeout):
        prompts.append(cmd[cmd.index('-p') + 1])
        on_output('```json\n{"ideas": [{"title": "Idea", "why": "w", "proof": []}]}\n```\n', 'out')
        return 0

    httpd = server.make_server(db, port=0, agent=agent.AgentRunner(db, runner=fake))
    httpd.prompts = prompts
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def test_welcome_writes_the_profile_once(quiet_live, profile_file):
    h = {'X-Reel': '1'}
    assert b'data-welcome="1"' in req(quiet_live, 'GET', '/')[2]
    form = {'name': 'Sachin', 'handle': 'theboringfounder', 'spoken': 'hinglish', 'captions_in': 'hinglish',
            'accent': '#c8f73e', 'look': 'tech-talking-head', 'cta': '', 'jargon': 'LLM, PM, Razorpay'}
    assert req(quiet_live, 'POST', '/api/profile', {**form, 'accent': 'lime'}, h)[0] == 400 and not profile_file.exists()
    status, _, body = req(quiet_live, 'POST', '/api/profile', form, h)
    assert status == 200 and json.loads(body)['spoken'] == 'hinglish'
    p = load_profile(profile_file)
    assert (p.get('creator.name'), p.get('creator.handle'), p.language) == ('Sachin', '@theboringfounder', 'hi')
    assert 'romanized Hinglish' in p.get('captions.script') and p.vocabulary.endswith('LLM, PM, Razorpay')
    assert p.brand == ('default', {'accent': '#C8F73E'}) and p.default_style == 'tech-talking-head'
    assert p.get('style.cta') == 'Follow for more'  # an empty answer keeps the default
    assert b'data-welcome' not in req(quiet_live, 'GET', '/')[2]
    assert req(quiet_live, 'POST', '/api/profile', form, h)[0] == 400  # never twice
    profile_file.write_text(json.dumps({**json.loads(profile_file.read_text()), 'after_render': ['token-log', 'git-commit']}))
    status, _, body = req(quiet_live, 'PUT', '/api/profile', {'look': 'faceless'}, h)
    p = load_profile(profile_file)
    assert status == 200 and p.default_style == 'faceless' and p.get('creator.name') == 'Sachin'
    assert p.after_render == ['token-log', 'git-commit']  # everything else in studio.json is kept


def test_ideas_work_without_youtube_and_youtube_actions_are_guarded(quiet_live, db):
    h = {'X-Reel': '1'}
    o = json.loads(req(quiet_live, 'GET', '/api/youtube/overview')[2])
    assert set(o) == {'youtube', 'ideas', 'my_ideas', 'busy'} and not o['youtube']['connected']
    status, _, body = req(quiet_live, 'POST', '/api/ideas/refresh', {}, h)
    assert status == 200
    quiet_live.app.agent.wait()
    assert 'research on the web' in quiet_live.prompts[0] and db.job(json.loads(body)['job'])['status'] == 'applied'
    for method, path, body in (('POST', '/api/youtube/sync', {}), ('POST', '/api/comments/draft', {}),
                               ('POST', '/api/weekly/run', {}), ('POST', '/api/videos/abcdefgh/generate', {}),
                               ('PUT', '/api/videos/abcdefgh', {'approve': True, 'title': 'x'}),
                               ('POST', '/api/videos/abcdefgh/make-thumbnail', {'text': 'a'}),
                               ('POST', '/api/comments/c1/post', {'text': 'hi'})):
        status, _, out = req(quiet_live, method, path, body, h)
        assert status == 400 and 'Connect YouTube' in json.loads(out)['error'], path
    assert len(quiet_live.prompts) == 1  # no agent run was started by the guarded calls


def test_settings_save_per_section(quiet_live, db):
    h = {'X-Reel': '1'}
    before = db.settings()
    status, _, body = req(quiet_live, 'PUT', '/api/settings', {'comment_replies': 'draft', 'idea_topics': ['pm interviews']}, h)
    s = json.loads(body)
    assert status == 200 and s['comment_replies'] == 'draft' and s['instagram_accounts'] == before['instagram_accounts']
    assert "'{prompt}'" in s['agent_command_text']  # shown as readable text
    cmd = "claude -p '{prompt}' --allowedTools 'Read,Bash(./reel:*)'"
    status, _, body = req(quiet_live, 'PUT', '/api/settings', {'agent_command': cmd}, h)
    assert status == 200 and db.settings()['agent_command'] == ['claude', '-p', '{prompt}', '--allowedTools', 'Read,Bash(./reel:*)']
    assert req(quiet_live, 'PUT', '/api/settings', {'edit_agent_command': 'copilot -s'}, h)[0] == 400  # no {prompt}
    assert req(quiet_live, 'PUT', '/api/settings', {'instagram_accounts': ['@a']}, h)[0] == 200
    assert db.settings()['comment_replies'] == 'draft' and db.settings()['instagram_accounts'] == ['@a']


# --- round 4: thumbnail designer, video improve, partial-update UI ----------------------------------------------------

def jpeg_bytes(size=(400, 300)):
    import io

    buf = io.BytesIO()
    Image.new('RGB', size, (200, 80, 40)).save(buf, 'JPEG')
    return buf.getvalue()


def test_variant_props_per_layout(tmp_path):
    photo = png(tmp_path / 'p.png', (300, 400))
    for layout in designer.LAYOUTS:
        p = designer.variant_props(photo, 'Graded *every* answer', stamp='≈550→20', layout=layout, cutout=True, accent='#FFF957')
        assert (p['layout'], p['cutout'], p['accent'], p['stamp']) == (layout, True, '#FFF957', '≈550→20')
        assert p['image'].startswith('data:image/png;base64,') and 'side' not in p
    assert designer.variant_props(None, 'Hi', layout='split', cutout=True, accent='#000000')['cutout'] is False  # no photo
    with pytest.raises(ReelError, match='layout'):
        designer.variant_props(photo, 'Hi', layout='diagonal', cutout=False, accent='#000000')
    with pytest.raises(ReelError, match='10 characters'):
        designer.variant_props(photo, 'Hi', stamp='12345678901', layout='split', cutout=False, accent='#000000')
    assert designer.thumbs_cmd(Path('/x/jobs.json')) == ['node', 'scripts/thumbs.mjs', '/x/jobs.json']


def test_photo_library_upload_and_path_safety(db):
    import io

    data = jpeg_bytes((3000, 2000))
    p = designer.save_upload(io.BytesIO(data), len(data), 'Me at desk.JPG')
    f = designer.photo_path(p['id'])
    with Image.open(f) as im:
        assert im.format == 'PNG' and max(im.size) == designer.MAX_SIDE
    assert p['name'] == 'Me at desk.JPG' and [x['id'] for x in designer.list_photos()] == [p['id']]
    for bad in ('../studio', '..', 'abc', 'x' * 12, '/etc/passwd', ''):
        with pytest.raises(ReelError, match='bad photo id'):
            designer.photo_path(bad)
    with pytest.raises(ReelError, match='photos only'):
        designer.save_upload(io.BytesIO(b'x'), 1, 'notes.txt')
    with pytest.raises(ReelError, match='not a photo'):
        designer.save_upload(io.BytesIO(b'not an image'), 12, 'fake.png')
    assert [x['id'] for x in designer.list_photos()] == [p['id']]  # the failed ones left nothing behind
    designer.delete_photo(p['id'])
    assert designer.list_photos() == [] and not list(designer.photos_dir().iterdir())


def test_photo_upload_route_and_image_route(live):
    c = http.client.HTTPConnection('127.0.0.1', live.app.port, timeout=10)
    data = jpeg_bytes()
    c.request('POST', '/api/photos/upload?name=me.jpg', body=data, headers={'X-Reel': '1'})
    r = c.getresponse()
    p = json.loads(r.read())
    assert r.status == 200 and p['url'] == f'/api/photos/{p["id"]}/image'
    status, headers, body = req(live, 'GET', p['url'])
    assert status == 200 and headers['Content-Type'] == 'image/png' and body[:4] == b'\x89PNG'
    assert req(live, 'GET', '/api/photos/..%2F..%2Fstudio.db/image')[0] == 404
    assert req(live, 'GET', f'/api/photos/{p["id"]}/image?cut=1')[0] == 404  # no cutout yet
    assert req(live, 'POST', '/api/photos/upload?name=me.jpg', None)[0] == 403  # CSRF
    assert req(live, 'DELETE', f'/api/photos/{p["id"]}', None, {'X-Reel': '1'})[0] == 200
    assert req(live, 'GET', p['url'])[0] == 404


def fake_renderer(calls):
    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[:2] == ['node', 'scripts/thumbs.mjs']:
            for job in json.loads(Path(cmd[2]).read_text()):
                png(Path(job['output']))
        return type('R', (), {'returncode': 0, 'stdout': b'', 'stderr': ''})()
    return run


def test_variants_fall_back_without_rembg(db, monkeypatch):
    import io

    monkeypatch.setattr(designer, 'rembg_available', lambda: False)
    monkeypatch.setattr(designer, 'brand', lambda: ('#FFF957', '#0E0E0E'))
    iid = db.add_item('Replay')
    photo = designer.save_upload(io.BytesIO(jpeg_bytes()), len(jpeg_bytes()), 'me.jpg')
    calls = []
    res = designer.render_variants(db, iid, photo=photo['id'], use_cutout=True, text='Graded *every* answer', stamp='4/10',
                                   layouts=['face-left', 'split', 'nope'], run=fake_renderer(calls))
    assert 'no cutout' in res['note'] and 'not installed' in res['note']
    assert [t['layout'] for t in res['thumbs']] == ['face-left', 'split'] and all(t['ok'] for t in res['thumbs'])
    assert len(calls) == 1 and calls[0][:2] == ['node', 'scripts/thumbs.mjs']  # one bundle for every variant
    assert len(db.thumbnails(iid)) == 2
    monkeypatch.setattr(designer.importlib.util, 'find_spec', lambda name: None)
    monkeypatch.setattr(designer.shutil, 'which', lambda name: '/opt/uv' if name == 'uv' else None)
    assert designer.install_cmd()[:3] == ['/opt/uv', 'pip', 'install'] and designer.install_cmd()[-1] == 'rembg[cpu]'


def test_cutout_runs_in_a_subprocess_and_is_cached(db, monkeypatch):
    import io

    monkeypatch.setattr(designer, 'rembg_available', lambda: True)
    photo = designer.save_upload(io.BytesIO(jpeg_bytes()), len(jpeg_bytes()), 'me.jpg')
    calls = []

    def run(cmd, **kw):
        calls.append((cmd, kw['env']['U2NET_HOME']))
        Image.new('RGBA', (10, 10)).save(cmd[-1])
        return type('R', (), {'returncode': 0, 'stderr': ''})()

    out = designer.cutout(photo['id'], run)
    assert out.name.endswith('.cut.png') and calls[0][0][1:4] == ['-m', 'reelstudio.dashboard.designer', 'cutout']
    assert calls[0][1].endswith('assets/models/rembg')
    designer.cutout(photo['id'], run)
    assert len(calls) == 1 and designer.photo_info(photo['id'])['cut']


def test_caption_download_request_and_subtitles_to_timed_text(db):
    vtt = ('WEBVTT\nKind: captions\n\n00:00:00.000 --> 00:00:02.000\nSo <c>each</c> one\n\n'
           '00:00:02.000 --> 00:00:04.000\nSo each one\n\n00:01:12.500 --> 00:01:15.000\nwe grade &amp; learn\n')
    fake = (youtube.FakeTransport()
            .add('GET https://www.googleapis.com/youtube/v3/captions?', 200, {'items': [
                {'id': 'asr1', 'snippet': {'trackKind': 'asr', 'language': 'en'}},
                {'id': 'std1', 'snippet': {'trackKind': 'standard', 'language': 'en'}}]})
            .add('GET https://www.googleapis.com/youtube/v3/captions/std1', 200, vtt.encode()))
    used = []
    yt = youtube.YouTube(fake, token=lambda: 'T', on_quota=used.append)
    text, source = youtube.video_transcript(db, yt, 'vid123', 'No project matches this title')
    dl = fake.calls[1]
    assert 'videoId=vid123' in fake.calls[0]['url'] and dl['url'].endswith('/captions/std1?tfmt=vtt')
    assert dl['headers']['Authorization'] == 'Bearer T' and used == [50, 200]
    assert text == '[0:00] So each one\n[1:12] we grade & learn' and source == 'YouTube captions (en)'
    srt = '1\n00:00:01,000 --> 00:00:02,500\nHello there\n\n2\n01:02:03,000 --> 01:02:04,000\n<i>World</i>\n'
    assert youtube.parse_subtitles(srt) == [(1.0, 'Hello there'), (3723.0, 'World')]
    assert youtube.timed_text([(0, 'a'), (3, 'b'), (3723, 'c')]) == '[0:00] a b\n[1:02:03] c'
    nothing = youtube.YouTube(youtube.FakeTransport().add('captions', 200, {'items': []}), token=lambda: 'T')
    assert youtube.video_transcript(db, nothing, 'v', '') == ('', 'this video has no captions on YouTube yet')


def test_improve_draft_then_approve_keeps_category_id(db, studio):
    youtube.save_client(json.dumps({'installed': {'client_id': 'c', 'client_secret': 's'}}))
    youtube.write_private(youtube.token_path(), {'refresh_token': 'r', 'access_token': 'a', 'expires_at': time.time() + 3600})
    snippet = {'title': 'Old title', 'description': 'Old description', 'tags': ['old'], 'categoryId': '27', 'defaultLanguage': 'en'}
    fake = (youtube.FakeTransport()
            .add('GET https://www.googleapis.com/youtube/v3/videos', 200, {'items': [{'snippet': snippet}]})
            .add('GET https://www.googleapis.com/youtube/v3/captions?', 200, {'items': []})
            .add('PUT https://www.googleapis.com/youtube/v3/videos', 200, {'id': 'vid12345'}))
    prompts = []

    def fake_cli(cmd, cwd, on_output, timeout):
        prompts.append(cmd[cmd.index('-p') + 1])
        on_output('Better promise.\n```json\n{"title": "I graded my own interview", "description": "Hook line that is long '
                  'enough to count as a hook for the viewer.\\n0:00 A", "tags": ["pm", "interview"]}\n```\n', 'out')
        return 0

    app = server.App(db, agent=agent.AgentRunner(db, runner=fake_cli), transport=fake)
    assert app.video_meta('vid12345')['current'] == {'title': 'Old title', 'description': 'Old description', 'tags': ['old'],
                                                     'category': '27'}
    job = app.improve_video('vid12345')['job']
    app.agent.wait()
    j = db.job(job)
    assert j['status'] == 'draft' and j['result']['title'] == 'I graded my own interview'
    assert 'Old description' in prompts[0] and 'No transcript is available' in prompts[0]
    assert 'no transcript' in j['log']
    with pytest.raises(ReelError, match='Approve'):
        app.update_meta('vid12345', {'title': 'x'})
    with pytest.raises(ReelError, match='note'):
        app.update_meta('vid12345', {'approve': True, 'title': 'T', 'description': 'Hook. [UNVERIFIED: the role]'})
    # "Use this" for the title only: the description stays as it is on YouTube
    app.update_meta('vid12345', {'approve': True, 'title': j['result']['title'], 'description': None, 'tags': 'pm, interview'})
    put = [c for c in fake.calls if c['method'] == 'PUT'][-1]
    body = json.loads(put['body'])
    assert body['snippet'] == {'title': 'I graded my own interview', 'description': 'Old description', 'tags': ['pm', 'interview'],
                               'categoryId': '27', 'defaultLanguage': 'en'}


def test_jobs_can_be_cancelled_and_pulse_reports_them(db):
    ran = []
    runner = agent.AgentRunner(db, runner=lambda *a: ran.append(a) or 0)
    job = runner.submit('video_improve', 'P', start=False, prepare=lambda log: 'PROMPT')
    assert runner.cancel(job)['status'] == 'cancelled'
    assert runner.run(job)['status'] == 'cancelled' and ran == []
    with pytest.raises(ReelError, match='cancelled'):
        runner.cancel(job)
    bad = runner.submit('video_improve', '', start=False, prepare=lambda log: (_ for _ in ()).throw(ReelError('captions refused')))
    j = runner.run(bad)
    assert j['status'] == 'failed' and 'captions refused' in j['log']
    app = server.App(db, agent=runner)
    p = app.pulse({'jobs': [f'{job},{bad},999']})
    assert set(p['jobs']) == {job, bad} and p['jobs'][bad]['status'] == 'failed' and 'captions refused' in p['jobs'][bad]['log_tail']
    assert {'week', 'videos', 'uploads', 'comments', 'ideas', 'reels'} <= set(p['stamps'])


def test_the_ui_script_parses():
    import shutil
    import subprocess

    if not shutil.which('node'):
        pytest.skip('node not installed')
    js = Path(server.STATIC / 'app.js')
    r = subprocess.run(['node', '--check', str(js)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    src = js.read_text()
    assert 'innerHTML = html' not in src.split('function setHTML')[0]  # only setHTML writes parts
    assert "addEventListener('keydown'" in src and 'Escape' in src  # Esc closes the modals


# --- round 5: YouTube pages (video grid filters, comment inbox) ----------------------------------------------------

def test_video_grid_filter_search_sort_and_pages():
    vids = [{'id': f'v{i}', 'title': f'Interview {i}' if i % 2 else f'Short clip {i}', 'duration': 45 if i % 2 == 0 else 900,
             'published': f'2026-12-{i + 1:02d}', 'views': (i * 37) % 100, 'drops': [{'drop': i / 100}]} for i in range(30)]
    vids.append({'id': 'tagged', 'title': 'Hiring tips #shorts', 'duration': 400, 'published': '2025-01-01'})
    r = views.filter_videos(vids)
    assert r['counts'] == {'all': 31, 'long': 15, 'short': 16} and (r['page'], r['pages'], len(r['videos'])) == (1, 3, 12)
    assert r['videos'][0]['id'] == 'v29'  # newest first
    assert views.video_kind(vids[-1]) == 'short' and views.video_kind({'duration': 0}) == 'long'
    assert views.video_kind({'duration': 95}) == 'short' and views.video_kind({'duration': 181}) == 'long'
    shorts = views.filter_videos(vids, kind='short', page=2)
    assert all(views.video_kind(v) == 'short' for v in shorts['videos']) and shorts['page'] == 2 and len(shorts['videos']) == 4
    assert views.filter_videos(vids, page=99)['page'] == 3 and views.filter_videos(vids, page=-1)['page'] == 1
    found = views.filter_videos(vids, q='INTERVIEW 2')  # every word, any case
    assert [v['id'] for v in found['videos']] == ['v29', 'v27', 'v25', 'v23', 'v21'] and found['counts']['all'] == 5
    assert views.filter_videos(vids, sort='views')['videos'][0]['views'] == max(v.get('views', 0) for v in vids)
    assert views.filter_videos(vids, sort='dropoff')['videos'][0]['id'] == 'v29'
    assert views.filter_videos(vids, kind='bogus', sort='bogus')['kind'] == 'all'


def test_comment_inbox_tabs_counts_and_video_filter():
    rows = [
        {'id': 'a', 'video_id': 'v1', 'video_title': 'One', 'text': 'How did you prep?', 'status': 'new', 'published_at': '2027-01-01T03'},
        {'id': 'b', 'video_id': 'v1', 'video_title': 'One', 'text': 'Thanks!', 'status': 'draft', 'published_at': '2027-01-01T02'},
        {'id': 'c', 'video_id': 'v2', 'video_title': 'Two', 'text': 'Great', 'status': 'posted', 'auto': 1,
         'published_at': '2027-01-01T01'},
        {'id': 'd', 'video_id': 'v2', 'video_title': 'Two', 'text': 'Why?', 'status': 'posted', 'auto': 0, 'published_at': '2027-01-01T04'},
        {'id': 'e', 'video_id': 'v2', 'video_title': 'Two', 'text': 'spam', 'status': 'skipped', 'published_at': '2027-01-01T05'},
        {'id': 'f', 'video_id': 'v3', 'video_title': 'Three', 'text': 'done elsewhere', 'status': 'answered',
         'published_at': '2027-01-01T06'},
    ]
    r = views.comment_inbox(rows)
    assert r['counts'] == {'needs': 2, 'questions': 1, 'auto': 1, 'done': 2, 'skipped': 1}
    assert [c['id'] for c in r['comments']] == ['a', 'b'] and r['videos'] == [{'id': 'v1', 'title': 'One', 'count': 2}]
    assert [c['id'] for c in views.comment_inbox(rows, tab='questions')['comments']] == ['a']
    assert [c['id'] for c in views.comment_inbox(rows, tab='done')['comments']] == ['f', 'd']  # newest first
    only_v2 = views.comment_inbox(rows, tab='done', video='v2')
    assert [c['id'] for c in only_v2['comments']] == ['d']
    assert only_v2['counts'] == {'needs': 0, 'questions': 0, 'auto': 1, 'done': 1, 'skipped': 1}
    assert {v['id'] for v in only_v2['videos']} == {'v2', 'v3'}  # the dropdown still lists every video of the tab
    assert views.comment_inbox(rows, tab='nope')['tab'] == 'needs'


def test_youtube_page_endpoints_and_bulk_post(quiet_live, db):
    h = {'X-Reel': '1'}
    assert req(quiet_live, 'GET', '/api/youtube/videos?kind=short')[0] == 400  # not connected
    youtube.save_client(json.dumps({'installed': {'client_id': 'c', 'client_secret': 's'}}))
    youtube.write_private(youtube.token_path(), {'refresh_token': 'r', 'access_token': 'a', 'expires_at': time.time() + 3600})
    for i in range(14):
        db.upsert_video(f'vid{i:05d}', {'title': f'Video {i}', 'duration': 30 if i < 4 else 600, 'published': f'2026-12-{i + 1:02d}'})
    status, _, body = req(quiet_live, 'GET', '/api/youtube/videos?kind=long&sort=newest&page=2&q=video')
    r = json.loads(body)
    assert status == 200 and (r['total'], r['page'], r['pages'], len(r['videos'])) == (10, 1, 1, 10)  # page clamped
    assert r['videos'][0]['kind'] == 'long' and r['counts'] == {'all': 14, 'long': 10, 'short': 4}
    assert json.loads(req(quiet_live, 'GET', '/api/youtube/videos?page=abc')[2])['page'] == 1
    for cid, text, draft in (('c1', 'Thank you!', 'Thanks a lot!'), ('c2', 'What mic?', ''), ('c3', 'Great video', 'Thanks!')):
        db.upsert_comment({'id': cid, 'video_id': 'vid00001', 'text': text, 'published_at': '2027-01-01T00:00:00Z'})
        if draft:
            db.update_comment(cid, status='draft', draft=draft)
    r = json.loads(req(quiet_live, 'GET', '/api/youtube/comments?tab=needs')[2])
    assert [c['id'] for c in r['comments']] == ['c1', 'c2', 'c3'] and [c['simple'] for c in r['comments']] == [True, False, True]
    assert r['counts']['questions'] == 1
    assert req(quiet_live, 'POST', '/api/comments/bulk-post', {'ids': ['c1']}, h)[0] == 400  # needs the confirm
    posted = []
    quiet_live.app.transport = type('T', (), {'request': lambda self, m, url, headers=None, body=None, timeout=0: (
        posted.append(json.loads(body)), youtube.Response(200, {}, json.dumps({'id': f'r{len(posted)}'}).encode()))[1]})()
    status, _, body = req(quiet_live, 'POST', '/api/comments/bulk-post', {'ids': ['c1', 'c2', 'c3'], 'confirm': True}, h)
    r = json.loads(body)
    assert status == 200 and r['posted'] == ['c1', 'c3'] and r['failed'] == [{'id': 'c2', 'error': 'no draft to post'}]
    assert [p['snippet']['textOriginal'] for p in posted] == ['Thanks a lot!', 'Thanks!']
    assert json.loads(req(quiet_live, 'GET', '/api/youtube/comments?tab=done')[2])['counts']['done'] == 2


def test_meta_checks_flag_leftover_ai_notes():
    bad = ('Round 1 is cleared, and now it is time for Round 2 of the process.\n[UNVERIFIED: the company is not known. '
           'Add it here before publishing.]\nNo chapters or links exist, so none were kept or added.')
    cs = {c['id']: c for c in server.App.meta_checks({'title': 'Round 2', 'description': bad})}
    assert cs['notes']['level'] == 'fail' and 'UNVERIFIED' in cs['notes']['detail']
    assert checks.notes_check('none were kept or added')[0] is False and checks.notes_check('TODO: hook')[0] is False
    assert checks.notes_check('I added 3 chapters [0:00] and a note on pricing')[0] is True


def test_link_placeholders_block_the_upload_and_fixed_links_are_checked():
    fixed = 'FOLLOW:\n@me - https://www.instagram.com/me'
    pkg = {'title': 'Round 2', 'description': 'A real hook sentence about the interview and what you learn.\n'
           '[LINK: Shorts from this interview]\n#ai', 'chapters': ''}
    cs = {c.id: c for c in checks.evaluate('youtube_long', package=pkg, thumbnail=None, checklist={}, fixed_links=fixed)}
    assert cs['notes'].level == 'fail' and '[LINK' in cs['notes'].detail
    assert cs['fixed_links'].level == 'warn'
    pkg['description'] = pkg['description'].replace('[LINK: Shorts from this interview]', fixed)
    cs = {c.id: c for c in checks.evaluate('youtube_long', package=pkg, thumbnail=None, checklist={}, fixed_links=fixed)}
    assert cs['notes'].ok and cs['fixed_links'].ok


def test_link_catalog_offers_only_real_links(db):
    iid = db.add_item('Interview Replay', targets=['youtube_long', 'youtube_short'])
    long_t, short_t = db.item(iid)['targets']
    db.update_target(long_t['id'], external_id='LONG1', url='https://youtu.be/LONG1')
    db.upsert_video('OLD1', {'title': 'Round 1', 'privacy': 'public', 'duration': 3000, 'published': '2026-12-01T00:00:00Z'})
    db.upsert_video('PRIV1', {'title': 'Draft', 'privacy': 'private', 'duration': 3000, 'published': '2026-12-02T00:00:00Z'})
    db.upsert_video('LONG1', {'title': 'Interview Replay', 'privacy': 'public', 'duration': 3000, 'published': '2026-12-03T00:00:00Z'})
    c = links.catalog(db, iid, exclude_target=short_t['id'])
    assert [x['url'] for x in c['related']] == ['https://youtu.be/LONG1']
    assert [x['url'] for x in c['recent']] == ['https://youtu.be/OLD1']  # not private, not already linked above
    block = links.prompt_block(c)
    assert 'instagram.com/theboringfounder' in block and 'never write a placeholder' in block and 'OLD1' in block


def test_link_a_waiting_entry_to_its_video_and_delete_entries(live, db):
    app = live.app
    iid = db.add_item('Interview Call', targets=[{'platform': 'instagram_reel', 'account': '@x'}, 'youtube_short'])
    reel_t, short_t = db.item(iid)['targets']
    db.upsert_video('FB1InID2GeU', {'title': 'Round 2 begins', 'privacy': 'public', 'published': '2026-12-27T13:00:25Z'})
    with pytest.raises(ReelError):
        app.link_target(short_t['id'], {'video': 'https://example.com/nope'})
    t = app.link_target(short_t['id'], {'video': 'https://youtube.com/shorts/FB1InID2GeU?si=abc'})
    assert t['external_id'] == 'FB1InID2GeU' and t['status'] == 'Published' and t['url'] == 'https://youtu.be/FB1InID2GeU'
    other = db.add_item('Other', targets=['youtube_short'])
    with pytest.raises(ReelError):  # one video, one entry
        app.link_target(db.item(other)['targets'][0]['id'], {'video': 'FB1InID2GeU'})
    app.delete_target(short_t['id'])
    assert [x['id'] for x in db.item(iid)['targets']] == [reel_t['id']]  # the reel entry stays
    app.delete_target(reel_t['id'])
    assert all(it['id'] != iid for it in db.items())  # nothing left on it: the item goes too


def test_dashboard_brief_counts_what_needs_you(live, db, studio):
    db.add_item('Ready', targets=[{'platform': 'youtube_long', 'file': 'output/v.mp4'}])
    (studio / 'output' / 'v.mp4').write_bytes(b'x')
    d = live.app.dashboard()
    assert {n['text'] for n in d['needs']} == {'Videos ready to upload to YouTube'}
    assert set(d['cadence']) == {'youtube_long', 'youtube_short', 'instagram_reel'} and d['cadence']['youtube_long']['goal'] == 1
