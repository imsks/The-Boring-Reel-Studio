"""plan.json for Interview Replay #01 v2 pilot (mentor style), from edl.json + words.json. Every cue is a quoted phrase inside a
named clip (cue('ch4_a2', 'they lose money.')), so a wrong phrase fails loudly instead of drifting.
    python3 work/interview_replay_01/build_plan.py
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
EDL = {s['label']: s for s in json.loads((HERE / 'edl.json').read_text())}
WORDS = json.loads((HERE / 'words.json').read_text())
TOK = [re.sub(r'[^a-z0-9$%]', '', w['w'].lower()) for w in WORDS]
CAM = 700  # camera column width px (dims cover only this)


def seg(label):
    return EDL[label]


def cue(label, phrase, end=False, off=0.0):
    """'@i' (start) / '@ie' (end) of a phrase inside a clip; optional offset in seconds."""
    s = seg(label)
    p = [re.sub(r'[^a-z0-9$%]', '', t.lower()) for t in phrase.split()]
    p = [t for t in p if t]
    for i in range(s['w0'], s['w1'] - len(p) + 2):
        if TOK[i:i + len(p)] == p:
            ref = f"@{i + len(p) - 1}e" if end else f'@{i}'
            return ref + (f'{off:+g}' if off else '')
    raise SystemExit(f'{label}: phrase not found: {phrase!r}')


def t(label, key='s', off=0.0):
    return round(seg(label)[key] + off, 3)


ov = []
add = ov.append
GRADES = []  # (label, grade, at) filled per chapter; every HUD shows all of them


def grade_at(label, g, at):
    GRADES.append({'label': label, 'g': g, 'at': at})


def dim(s, e, w=CAM, strength=0.6):
    add({'type': 'dim', 's': s, 'e': e, 'w': w, 'strength': strength})


def chapter(s, n, title, sub, dur=3.0):
    add({'type': 'chapter', 's': s, 'e': round(s + dur, 3) if isinstance(s, (int, float)) else f'{s}+{dur}',
         'kicker': f'Chapter {n:02d}', 'title': title, 'sub': sub})


def q(s, e, text, **kw):
    add({'type': 'qcard', 's': s, 'e': e, 'text': text, **kw})


def notes(s, e, items, y=0.67, **kw):
    add({'type': 'notes', 's': s, 'e': e, 'y': y, 'items': items, **kw})


def n(text, kind, at):
    return {'text': text, 'kind': kind, 'at': at}


def stamp(s, e, g, label, note, y=0.5, size=220):
    add({'type': 'grade', 's': s, 'e': e, 'grade': g, 'label': label, 'note': note, 'y': y, 'size': size})


def pause(label, text='How would *you* answer?', sub='Say it out loud. Then watch mine.'):
    s = seg(label)
    dim(s['s'], s['e'])
    add({'type': 'pause', 's': s['s'], 'e': s['e'], 'y': 0.69, 'secs': int(s['e'] - s['s'] - 1), 'text': text, 'sub': sub})



def mentor(label, title, blocks, **kw):
    s = seg(label)
    dim(s['s'], s['e'])
    add({'type': 'breakdown', 's': s['s'], 'e': s['e'], 'y': 0.55, 'kicker': 'Mentor · pause', 'title': title, **kw,
         'blocks': [{**b, 'at': round(s['s'] + b['at'], 2)} for b in blocks]})


def rel(label, off):
    return round(seg(label)['s'] + off, 2)


SCORES = []


def score(label, g, at):
    SCORES.append({'label': label, 'g': g, 'at': at})


DIS = 'AI-generated illustration · not what Sachin wrote in the interview'

# ---- cold open -------------------------------------------------------------------------------------------------------
q(t('co_flat'), t('co_score'), 'Conversion is *stuck at 20% for two quarters*. What do you do?', y=0.3, label='The product case',
  markAt=cue('co_flat', 'flattened'))
notes(t('co_answer'), t('co_score'), [n('Straight to solutions. *No diagnosis yet.*', 'bad', cue('co_answer', 'expand the market.'))], y=0.66, h=200)
dim(t('co_score'), t('co_score', 'e'), w=1920, strength=0.7)
add({'type': 'grade', 's': t('co_score'), 'e': t('co_score', 'e'), 'grade': '4/10', 'size': 170, 'label': 'The product case',
     'note': "Let's pause it and see *how a pro would think.*"})
dim(t('title'), t('title', 'e'), w=1920, strength=0.93)
add({'type': 'chapter', 's': t('title'), 'e': t('title', 'e'), 'x': 0.5, 'y': 0.46, 'w': 1560, 'size': 84,
     'kicker': 'Real interview · 6.5 years full-stack · round 1', 'title': 'My real interview,\n*paused after every question.*',
     'sub': 'Try each question before I answer. Then see how a pro would think.'})

# ---- Q1 intro --------------------------------------------------------------------------------------------------------
q(t('ch1_q'), t('ch1_pro'), "Let's start with a short *30-second introduction*.", label='Question 1 · Intro')
mentor('ch1_think', 'What is he really asking?', [
    {'kicker': 'The real question', 'tone': 'info', 'at': 0.4, 'text': 'Who are you, *in 30 seconds*, and why should I keep listening?'},
    {'kicker': 'How to think', 'tone': 'better', 'at': 3.2, 'steps': [{'text': 'Who'}, {'text': 'Scope'}, {'text': 'One proof'}, {'text': "What's next"}]}])
notes(t('ch1_a'), t('ch1_a', 'e'), [
    n('Years, role and team size in *15 seconds*', 'good', cue('ch1_a', 'platform team.', end=True)),
    n('Clear domain: signals for *US Nasdaq traders*', 'good', cue('ch1_a', 'investors and traders.', end=True)),
    n('No proof yet: *what did any of it change?*', 'bad', cue('ch1_a', 'done into it.', end=True))])
mentor('ch1_pro', 'Score and pro tip', [
    {'kicker': 'Did well', 'tone': 'good', 'at': 0.4, 'text': 'Clear and fast: *years, team, domain* in 15 seconds.'},
    {'kicker': 'Could do better', 'tone': 'bad', 'at': 3.4, 'text': 'No result. Nothing says *"and it worked"*.'},
    {'kicker': 'Pro version', 'tone': 'better', 'at': 6.6, 'text': '"…I lead a 3-person platform team; *we got alerts under 0.5 s for enterprise traders.* Next, I want more product ownership."'}],
    grade={'value': '6/10', 'at': rel('ch1_pro', 10.5)}, lesson={'text': 'End your intro with one result.', 'at': rel('ch1_pro', 12.0)})
score('Intro', '6/10', rel('ch1_pro', 10.5))

# ---- Q2 stack + role -------------------------------------------------------------------------------------------------
q(t('ch2_q1'), t('ch2_q2'), 'Mostly backend, frontend, *or both*?', label='Question 2 · Stack & role')
q(t('ch2_q2'), t('ch2_q3'), "What's your *tech stack*?", label='Question 2 · Stack & role')
notes(t('ch2_a2'), t('ch2_a2', 'e', 0.6), [
    n("9 tools in 18 seconds. *A list doesn't stick.*", 'bad', cue('ch2_a2', 'LangGraph'))])
q(t('ch2_q3'), t('ch2_pro'), 'Which part of the system do *you own*?', label='Question 2 · Stack & role')
notes(t('ch2_a3'), t('ch2_a3', 'e'), [
    n('Owns the core product: *dashboard UI + backend*', 'good', cue('ch2_a3', 'dashboard side.', end=True)),
    n('*Frontend + backend + DevOps*: no DevOps hire, so he runs deploys', 'good', cue('ch2_a3', 'as well as DevOps.', end=True))])
mentor('ch2_pro', 'Score and pro tip', [
    {'kicker': 'Did well', 'tone': 'good', 'at': 0.4, 'text': 'Strong ownership: *he runs DevOps too*.'},
    {'kicker': 'Could do better', 'tone': 'bad', 'at': 2.6, 'text': 'Tie each tool to a job: *Next for the dashboard, Lambdas for the signals*.'}],
    grade={'value': '5/10', 'at': rel('ch2_pro', 5.0)}, lesson={'text': 'Say what each tool was for.', 'at': rel('ch2_pro', 6.2)})
score('Stack', '5/10', rel('ch2_pro', 5.0))

# ---- Q3 alerting system ----------------------------------------------------------------------------------------------
q(t('ch3_q'), t('ch3_think'), "Whenever you ship a feature there's a *target goal*. You track whether it's *achieving that goal*. Walk us through a project.",
  size=38, markAt=cue('ch3_q', 'achieving that goal'), tag='THE REAL QUESTION: DID IT WORK?', label='Question 3 · A project')
mentor('ch3_think', 'What is he really asking?', [
    {'kicker': 'The real question', 'tone': 'info', 'at': 0.4, 'text': 'Pick a project *and prove it hit its goal*. He wants impact, not just architecture.'},
    {'kicker': 'The trap', 'tone': 'bad', 'at': 3.2, 'text': 'Spending all your time on *how it was built*.'},
    {'kicker': 'How to think', 'tone': 'better', 'at': 5.8, 'steps': [{'text': 'Goal'}, {'text': 'What we shipped'}, {'text': 'Metric before → after'}, {'text': 'What I learned'}]}])
pause('ch3_pause', text='Your turn: *which project*, and how did you measure it?', sub='Answer out loud first. Then watch mine.')
q(t('ch3_a'), t('ch3_a', 'e'), 'Walk us through a project, *and whether it hit its goal.*', label='Question 3 · A project', y=0.2, size=34)
notes(t('ch3_a'), t('ch3_a', 'e'), [
    n('Problem: traders *research stocks by hand*', 'info', cue('ch3_a', 'researching')),
    n('Piloted with *enterprise customers* first', 'good', cue('ch3_a', 'enterprise customers.', end=True)),
    n('A real latency budget: *under 0.5 s*', 'good', cue('ch3_a', '.5 seconds', end=True)),
    n('*Redis* caching for pushes every 15 min', 'good', cue('ch3_a', 'layer with Redis.', end=True)),
    n('2 minutes in: *how it was built*, never *whether it worked*', 'bad', cue('ch3_a', 'complete system.', end=True))], y=0.6, size=32)
b = seg('ch3_pro')
dim(b['s'], b['e'])
B = lambda x: round(b['s'] + x, 2)
add({'type': 'board', 's': b['s'], 'e': B(17.5), 'y': 0.52, 'kicker': 'Pro answer · drawn for you', 'title': 'The system, then the impact',
     'disclaimer': DIS, 'h': 600, 'items': [
        {'kind': 'box', 'id': 'ui', 'x': 40, 'y': 70, 'label': "Traders' dashboard", 'sub': 'React + Next', 'at': B(0.6)},
        {'kind': 'box', 'id': 'api', 'x': 440, 'y': 70, 'label': 'Alert rules', 'sub': 'Python Lambdas', 'at': B(1.6)},
        {'kind': 'box', 'id': 'es', 'x': 850, 'y': 20, 'w': 250, 'label': 'Elasticsearch', 'sub': 'signals', 'tone': 'info', 'at': B(2.6)},
        {'kind': 'box', 'id': 'rd', 'x': 850, 'y': 170, 'w': 250, 'label': 'Redis cache', 'sub': 'loads < 0.5 s', 'tone': 'ok', 'at': B(3.4)},
        {'kind': 'box', 'id': 'push', 'x': 440, 'y': 250, 'label': 'Push alerts', 'sub': 'every 15 min', 'at': B(4.4)},
        {'kind': 'arrow', 'from': 'ui', 'to': 'api', 'at': B(2.0)},
        {'kind': 'arrow', 'from': 'api', 'to': 'es', 'at': B(3.0), 'tone': 'info'},
        {'kind': 'arrow', 'from': 'api', 'to': 'rd', 'at': B(3.8), 'tone': 'ok', 'dashed': True},
        {'kind': 'arrow', 'from': 'push', 'to': 'ui', 'at': B(4.8)},
        {'kind': 'text', 'x': 40, 'y': 400, 'text': 'Goal: traders *stop researching by hand.*', 'at': B(7.0), 'size': 30},
        {'kind': 'text', 'x': 40, 'y': 450, 'text': 'Metric: *alert open rate · time to signal · renewals*, before → after', 'at': B(9.5), 'size': 30},
        {'kind': 'text', 'x': 40, 'y': 500, 'text': 'Learned: *what I would change next time*', 'at': B(12.0), 'size': 30}]})
add({'type': 'breakdown', 's': B(17.5), 'e': b['e'], 'y': 0.55, 'kicker': 'Mentor · score', 'title': 'Question 3',
     'blocks': [{'kicker': 'Did well', 'tone': 'good', 'at': B(17.9), 'text': 'Real engineering: *pilots, a 0.5 s budget, caching*.'},
                {'kicker': 'Could do better', 'tone': 'bad', 'at': B(20.4), 'text': 'He asked *"did it work?"*. The goal and the result never came up.'}],
     'grade': {'value': '6/10', 'at': B(23.5)}, 'lesson': {'text': 'Answer the question they asked. Then the one you wanted.', 'at': B(25.5)}})
score('Project', '6/10', B(23.5))

# one HUD per question
QS = [('ch1_q', 'Q1 · Intro', 'The 30-second intro'), ('ch2_q1', 'Q2 · Stack & role', 'What do you own?'),
      ('ch3_q', 'Q3 · A project', 'Did it work?')]
for k_, (lab, chap, title) in enumerate(QS):
    e_ = t(QS[k_ + 1][0]) if k_ + 1 < len(QS) else t('ch3_pro', 'e')
    add({'type': 'hud', 's': t(lab), 'e': e_, 'chapter': chap, 'title': title, 'slots': 3,
         'grades': [{**g, 'label': g['label']} for g in SCORES]})

plan = {
    'meta': {'title': 'Interview Replay #01 v2 pilot: mentor style', 'handle': '@theboringfounder',
             'notes': 'reel longform (cut.json, captions.json) + build_plan.py. Interview only, 1-10 scores, mentor pauses, board with AI disclaimer.'},
    'theme': 'tech', 'width': 1920, 'height': 1080, 'fps': 30, 'tail': 0,
    'source': {'video': 'work/interview_replay_01_v2/video.mp4', 'size': [1080, 1920],
               'panel': 'radial-gradient(110% 80% at 70% 10%, #1a1c21 0%, #0b0c0e 65%)', 'anchorY': 0.28,
               'frame': {'border': 0, 'radius': 28, 'tape': False, 'eye': 0.3,
                         'keys': [{'t': 0, 'x': 0.19, 'y': 0.5, 'w': 640, 'h': 1000, 'rot': 0, 'zoom': 1}]}},
    'voice': 'work/interview_replay_01_v2/voice.wav', 'zooms': [], 'progressBar': False,
    'music': {'name': 'lofi_sweet_september', 'gain_db': -24},
    'captions': {'file': 'captions.txt', 'style': 'minimal', 'upper': False, 'size': 36, 'weight': 600, 'active': 'none',
                 'x': 0.672, 'w': 1140, 'y': 0.905, 'align': 'left',
                 'speakers': {'I': {'label': 'Interviewer', 'color': '#8FB4FF'}, 'S': {'label': 'Sachin', 'color': '#FFFFFF'}}},
    'overlays': ov,
}
(HERE / 'plan.json').write_text(json.dumps(plan, indent=1, ensure_ascii=False))
print(f'plan.json: {len(ov)} overlays, scores: ' + ' '.join(f"{g['label']}={g['g']}" for g in SCORES))
