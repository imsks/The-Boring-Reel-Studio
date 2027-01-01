"""plan.json for Interview Replay #01 (full episode), from edl.json + words.json. Every cue is a quoted phrase inside a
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


# ---- cold open -------------------------------------------------------------------------------------------------------
add({'type': 'stat', 's': 0.1, 'e': cue('co_budget', 'can use.', end=True), 'x': 0.672, 'y': 0.46, 'scale': 1.7,
     'kicker': 'THE INTERVIEWER, ON HIS COMPANY', 'value': '$500', 'label': 'AI BUDGET PER ENGINEER', 'sub': 'every month, by default'})
add({'type': 'chapter', 's': t('co_commodity'), 'e': t('co_buy', 'e'), 'y': 0.46, 'kicker': 'The interviewer, on AI-first teams',
     'title': '“Coding has become\na *commodity*.”', 'size': 80, 'sub': '“Why put human energy on what you can buy with money?”'})
q(t('co_flat'), t('co_grade'), 'Conversion is *stuck at 20% for two quarters*. What do you do?', y=0.3, label='The product case',
  markAt=cue('co_flat', 'flattened'))
notes(cue('co_answer', 'So just'), t('co_grade'), [n('Straight to solutions. *No diagnosis yet.*', 'bad', cue('co_answer', 'expand the market.'))], y=0.66, h=200)
dim(t('co_grade'), t('co_grade', 'e'), w=1920, strength=0.7)
add({'type': 'grade', 's': t('co_grade'), 'e': t('co_grade', 'e'), 'grade': 'C', 'label': 'The product case', 'note': "Here's why, and *what I'd say now.*"})
dim(t('title'), t('title', 'e'), w=1920, strength=0.93)
add({'type': 'chapter', 's': t('title'), 'e': t('title', 'e'), 'x': 0.5, 'y': 0.46, 'w': 1560, 'size': 88,
     'kicker': 'Real interview · 6.5 years full-stack · round 1', 'title': 'I recorded my interview.\nThen I *graded every answer.*',
     'sub': 'Pause at ⏸ and answer before I do. The grades fill in at the top.'})

# ---- ch1 intro -------------------------------------------------------------------------------------------------------
chapter(t('ch1_q'), 1, 'The *30-second* intro', 'Round 1 · introductory', dur=2.7)
q(t('ch1_q', off=2.7), t('ch1_a', 'e'), "Let's start with a short *30-second introduction*.")
notes(cue('ch1_a', 'Yeah, so my name'), t('ch1_a', 'e'), [
    n('Years, role and team size in *15 seconds*', 'good', cue('ch1_a', 'platform team.', end=True)),
    n('Clear domain: signals for *US Nasdaq traders*', 'good', cue('ch1_a', 'investors and traders.', end=True)),
    n('Founding engineer before: *built the micro-frontend architecture*', 'info', cue('ch1_a', 'architecture around it')),
    n('No outcome yet: *what did any of it achieve?*', 'bad', cue('ch1_a', 'done into it.', end=True))])
grade_at('Intro', 'B', cue('ch1_a', 'Yeah.', end=True, off=0.3))
stamp(t('ch1_a', 'e'), t('ch1_a', 'e', 3.0), 'B', 'The intro', "Add one proof: *who → scope → one result → what's next*")

# ---- ch2 stack + role ------------------------------------------------------------------------------------------------
q(t('ch1_a', 'e', 3.0), t('ch2_q2'), 'Mostly backend, frontend, *or both*?')
q(t('ch2_q2'), t('ch2_q3'), "What's your *tech stack*?")
notes(t('ch2_a2'), t('ch2_a2', 'e', 0.6), [
    n("9 tools in 18 seconds. *A list doesn't stick.*", 'bad', cue('ch2_a2', 'LangGraph')),
    n('Tie each tool to a job: *React + Next for the dashboard, Python Lambdas for the signals*', 'idea', cue('ch2_a2', 'as well.', end=True))])
q(t('ch2_q3'), t('ch2_a3', 'e'), 'Which part of the Finsoft system do *you own*?')
notes(t('ch2_a3'), t('ch2_a3', 'e'), [
    n('Owns the core product: *dashboard UI + backend*', 'good', cue('ch2_a3', 'dashboard side.', end=True)),
    n('*Frontend + backend + DevOps*: no DevOps hire, so he runs deploys', 'good', cue('ch2_a3', 'as well as DevOps.', end=True)),
    n('Add scale: *services owned, deploys per week, uptime*', 'idea', cue('ch2_a3', 'all three.', end=True))])
grade_at('Stack', 'B-', t('ch2_a3', 'e', 0.3))
stamp(t('ch2_a3', 'e'), t('ch2_a3', 'e', 2.6), 'B-', 'Stack & role', "Ownership is strong. *Lists aren't.*")

# ---- ch3 alerting ----------------------------------------------------------------------------------------------------
chapter(t('ch2_a3', 'e', 2.6), 3, 'The *alerting* system', 'A question with a trap in it')
q(t('ch2_a3', 'e', 5.7), t('ch3_breakdown'), "Whenever you ship a feature there's a *target goal*. You track whether it's *achieving that goal*. Walk us through a project.",
  size=38, markAt=cue('ch3_q', 'achieving that goal'), tag='THE REAL QUESTION: DID IT WORK?')
pause('ch3_pause')
notes(t('ch3_a'), t('ch3_breakdown'), [
    n('Problem: traders *research stocks by hand*', 'info', cue('ch3_a', 'researching')),
    n('Piloted with *enterprise customers* first', 'good', cue('ch3_a', 'enterprise customers.', end=True)),
    n('A real latency budget: *under 0.5 s*', 'good', cue('ch3_a', '.5 seconds', end=True)),
    n('*Redis* caching for pushes every 15 min', 'good', cue('ch3_a', 'layer with Redis.', end=True)),
    n('2 minutes in: *how it was built*, never *whether it worked*', 'bad', cue('ch3_a', 'complete system.', end=True))], y=0.69, size=32)
b = seg('ch3_breakdown')
dim(b['s'], b['e'])
add({'type': 'breakdown', 's': b['s'], 'e': b['e'], 'y': 0.55, 'kicker': 'Breakdown · chapter 03', 'title': 'The alerting system',
     'blocks': [
         {'kicker': 'What he asked', 'tone': 'info', 'at': round(b['s'] + 0.5, 2), 'text': 'You shipped a feature with a target goal. *Did it achieve it?*'},
         {'kicker': 'What I answered', 'tone': 'bad', 'at': round(b['s'] + 3.3, 2), 'text': '*How it was built*: Lambdas, Elasticsearch, Redis, loads under 0.5 s. Great detail, but the goal and the result never came up.'},
         {'kicker': 'Stronger answer', 'tone': 'better', 'at': round(b['s'] + 7.3, 2), 'steps': [
             {'text': 'Goal', 'sub': 'stop manual research'}, {'text': 'Shipped', 'sub': 'alerts on strong signals'},
             {'text': 'Metric', 'sub': 'before → after'}, {'text': 'Learned', 'sub': "what I'd change"}]}],
     'grade': {'value': 'C+', 'at': round(b['s'] + 10.8, 2)}, 'lesson': {'text': 'Answer the question they asked. Then the one you wanted.', 'at': round(b['s'] + 12.8, 2)}})
grade_at('Alerts', 'C+', round(b['s'] + 10.8, 2))

# ---- ch4 Sara --------------------------------------------------------------------------------------------------------
chapter(t('ch4_q1'), 4, 'Cutting *returns*', 'Founding engineer at Sara, a Shopify returns product', dur=2.8)
q(t('ch4_q1', off=2.8), t('ch4_q2'), 'Sara: *B2C*, or...?')
q(t('ch4_q2'), t('ch4_q3'), 'It reduces e-commerce returns. *What is the core logic?*')
notes(t('ch4_a2'), t('ch4_q3'), [
    n('*The money problem in one line*: a sale earns, a return loses', 'good', cue('ch4_a2', 'they lose money.', end=True)),
    n('B2B2C: a *merchant dashboard* + a *shopper widget*', 'info', cue('ch4_a2', 'widget')),
    n('Shoppers choose: *return, exchange or store credit*', 'info', cue('ch4_a2', 'exchange')),
    n('ML *flags likely returns* before they happen', 'idea', cue('ch4_a2', 'machine learning'))])
q(t('ch4_q3'), t('ch4_a3', 'e'), 'A shopper is flagged as *likely to return*. What happens next?')
notes(t('ch4_a3'), t('ch4_a3', 'e'), [
    n('Merchant decides first, then *pickup integrations* (India + international)', 'good', cue('ch4_a3', 'integrations'))], h=200)
grade_at('Returns', 'A-', t('ch4_a3', 'e', 0.3))
stamp(t('ch4_a3', 'e'), t('ch4_a3', 'e', 3.0), 'A-', 'Returns at Sara', 'Open every product story *with the money problem.*')

# ---- ch5 ROI ---------------------------------------------------------------------------------------------------------
chapter(t('ch4_a3', 'e', 3.0), 5, 'Proving *ROI*', 'The follow-up that matters', dur=3.0)
q(t('ch4_a3', 'e', 6.0), t('ch5_q2'), 'You claim to *reduce returns*. How do you *show the merchant the value*?')
notes(t('ch5_a1'), t('ch5_q2'), [
    n('Right first metric: *returns before vs after*', 'good', cue('ch5_a1', 'reduced returns')),
    n('Example: 100 → 60 returns = *40% fewer*', 'info', cue('ch5_a1', 'reduction.', end=True))], h=260)
q(t('ch5_q2'), t('ch5_breakdown'), 'And in *dollars*? Shipping, commission... *everyone looks at the money.*', markAt=cue('ch5_q2', 'money part'))
pause('ch5_pause', text='Put a *dollar number* on it.', sub="What would you say? Then watch mine.")
notes(t('ch5_a2'), t('ch5_breakdown'), [
    n("*I'm not quite sure*: stops at the missing number", 'bad', cue('ch5_a2', 'not quite sure')),
    n('Names the factors: *cost to return, time, exchange offers*', 'info', cue('ch5_a2', 'incentive offer')),
    n('No formula, *no estimate*', 'bad', cue('ch5_a2', 'streamlined in there.', end=True))], y=0.69)
b = seg('ch5_breakdown')
dim(b['s'], b['e'])
add({'type': 'breakdown', 's': b['s'], 'e': round(b['s'] + 8.0, 2), 'y': 0.5, 'kicker': 'Breakdown · chapter 05', 'title': 'Proving ROI',
     'blocks': [
         {'kicker': 'What he asked', 'tone': 'info', 'at': round(b['s'] + 0.5, 2), 'text': 'Your product cuts returns. *How many dollars does the merchant save?*'},
         {'kicker': 'What I answered', 'tone': 'bad', 'at': round(b['s'] + 3.0, 2), 'text': "A 40% drop in returns, then *“I'm not quite sure, the tech team didn't track that.”*"}]})
add({'type': 'formula', 's': round(b['s'] + 8.0, 2), 'e': b['e'], 'y': 0.42, 'kicker': 'Stronger answer', 'title': 'Reason it out loud',
     'terms': [{'text': '$ saved', 'tone': 'ok', 'at': round(b['s'] + 8.4, 2)},
               {'op': '=', 'text': 'avoided returns × (reverse shipping + restocking + lost margin)', 'at': round(b['s'] + 9.2, 2)},
               {'op': '+', 'text': 'revenue kept via exchanges', 'at': round(b['s'] + 10.4, 2)},
               {'op': '−', 'text': 'cost of incentives', 'tone': 'danger', 'at': round(b['s'] + 11.4, 2)}],
     'sub': "“I don't have the exact number, *but this is how I'd compute it*, and these are the inputs we had.”", 'subAt': round(b['s'] + 12.6, 2)})
stamp(round(b['s'] + 14.5, 2), b['e'], 'C', 'Proving ROI', 'Interviewers forgive missing data. *Not missing reasoning.*', y=0.83, size=100)
grade_at('ROI', 'C', round(b['s'] + 14.5, 2))

# ---- ch6 product case ------------------------------------------------------------------------------------------------
chapter(t('ch6_q'), 6, 'The *product* case', 'The big one', dur=3.0)
q(t('ch6_q', off=3.0), t('ch6_breakdown'), 'Your course converts *20%, flat for two quarters*. How do you *grow the conversion rate*?',
  markAt=cue('ch6_q', 'flattened'))
notes(t('ch6_clarify'), t('ch6_pause'), [n('Asks *tech or product?* Good clarifying instinct', 'good', cue('ch6_clarify', 'product question?', end=True))], h=200)
pause('ch6_pause', text='What would *you* do first?', sub='Answer before I do. This is the big one.')
notes(t('ch6_a1'), t('ch6_breakdown'), [
    n('Ideas: *new verticals, freemium, upsell, A/B tests*', 'info', cue('ch6_a1', 'upsell')),
    n('Upsell raises *revenue per user*, not the *conversion rate*', 'bad', cue('ch6_a1', 'upselling')),
    n('Market insight: *learners in different countries* learn differently', 'idea', cue('ch6_a1', 'European')),
    n('Bundle: *one subscription* for everything', 'good', cue('ch6_a1', 'bundle this up')),
    n('Never asked: *where does the funnel leak?*', 'bad', cue('ch6_a2', 'deal with it.', end=True))], y=0.69, size=32)
b = seg('ch6_breakdown')
dim(b['s'], b['e'])
add({'type': 'breakdown', 's': b['s'], 'e': round(b['s'] + 9.0, 2), 'y': 0.5, 'kicker': 'Breakdown · chapter 06', 'title': 'The product case',
     'blocks': [
         {'kicker': 'What he asked', 'tone': 'info', 'at': round(b['s'] + 0.5, 2), 'text': 'Conversion is flat at 20%. *Grow the conversion rate.*'},
         {'kicker': 'What I answered', 'tone': 'bad', 'at': round(b['s'] + 3.0, 2), 'text': 'Five solutions in a row. *No diagnosis*, and upsell doesn\'t move conversion.'},
         {'kicker': 'Stronger answer', 'tone': 'better', 'at': round(b['s'] + 5.6, 2), 'steps': [
             {'text': 'Clarify'}, {'text': 'Funnel'}, {'text': 'Segment'}, {'text': 'Hypotheses'}, {'text': 'Prioritise'}, {'text': 'Experiment'}]}]})
add({'type': 'funnel', 's': round(b['s'] + 9.0, 2), 'e': b['e'], 'y': 0.42, 'kicker': 'Stronger answer', 'title': 'Find the leak first',
     'stages': [{'label': 'Landing page', 'sub': 'Instagram, search', 'at': round(b['s'] + 9.4, 2)},
                {'label': 'Sign-up', 'sub': 'visitor → account', 'at': round(b['s'] + 10.0, 2)},
                {'label': 'Activation', 'sub': 'first task done', 'at': round(b['s'] + 10.6, 2)},
                {'label': 'Paywall view', 'sub': 'sees the price', 'at': round(b['s'] + 11.2, 2)},
                {'label': 'Checkout', 'sub': 'starts paying', 'at': round(b['s'] + 11.8, 2)},
                {'label': 'Paid', 'sub': '20%', 'at': round(b['s'] + 12.4, 2)}],
     'leak': {'idx': 3, 'at': round(b['s'] + 14.0, 2), 'label': 'FIND THE BIGGEST DROP'}})
stamp(round(b['s'] + 17.5, 2), b['e'], 'C', 'The product case', 'Diagnose before you solve: *clarify → funnel → segment → test.*', y=0.86, size=100)
grade_at('Case', 'C', round(b['s'] + 17.5, 2))

# ---- ch7 metrics -----------------------------------------------------------------------------------------------------
chapter(t('ch7_q'), 7, 'Primary vs *guardrail*', 'Which number tells you what to do next?', dur=3.0)
q(t('ch7_q', off=3.0), t('ch7_breakdown'), 'Which *metric* would you track to know *what to do next*?')
notes(t('ch7_a'), t('ch7_breakdown'), [
    n('Primary: *time spent on courses*', 'info', cue('ch7_a', 'primary')),
    n('Time spent is an *input*. The goal is *paid conversion*', 'bad', cue('ch7_a', 'they are spending.', end=True)),
    n("Guardrail = subscriptions drop: that's the goal falling, *not a guardrail*", 'bad', cue('ch7_a', 'The guardrail metrics')),
    n('Real insight: *activation in the first minute*', 'good', cue('ch7_a', 'activation very quickly')),
    n('XP for every task: *a real engagement loop*', 'good', cue('ch7_a', "XP's for every"))], y=0.69, size=32)
b = seg('ch7_breakdown')
dim(b['s'], b['e'])
add({'type': 'tree', 's': b['s'], 'e': b['e'], 'y': 0.42, 'kicker': 'Stronger answer · chapter 07', 'title': 'The metric tree',
     'rows': [{'kicker': 'North star', 'tone': 'north', 'items': [{'text': 'Paid conversion rate', 'at': round(b['s'] + 0.6, 2)}]},
              {'kicker': 'Inputs', 'tone': 'input', 'items': [{'text': 'Activation', 'at': round(b['s'] + 1.8, 2)}, {'text': 'Time on content', 'at': round(b['s'] + 2.3, 2)},
                                                              {'text': 'XP earned', 'at': round(b['s'] + 2.8, 2)}, {'text': 'Paywall views', 'at': round(b['s'] + 3.3, 2)}]},
              {'kicker': 'Guardrails', 'tone': 'guard', 'items': [{'text': 'Refund rate', 'at': round(b['s'] + 4.6, 2)}, {'text': 'Churn', 'at': round(b['s'] + 5.1, 2)},
                                                                  {'text': 'Support tickets', 'at': round(b['s'] + 5.6, 2)}]}]})
stamp(round(b['s'] + 8.0, 2), b['e'], 'B-', 'Metrics', 'Primary = the goal. Guardrail = *what a win could hurt.*', y=0.82, size=100)
grade_at('Metrics', 'B-', round(b['s'] + 8.0, 2))

# ---- ch8 AI workflow -------------------------------------------------------------------------------------------------
chapter(t('ch8_q1'), 8, 'The *AI* workflow', 'The strongest answer of the interview', dur=2.6)
q(t('ch8_q1', off=2.6), t('ch8_q2'), 'Are you using any *AI coding agents*?')
notes(t('ch8_a1'), t('ch8_q2'), [n('Claude Code · Copilot for reviews · Cursor · Claude + Gemini for research', 'info', cue('ch8_a1', 'Gemini'))], h=200)
q(t('ch8_q2'), t('ch8_q3'), 'Walk me through it: *problem statement → delivery*.')
notes(t('ch8_a2'), t('ch8_q3'), [
    n('Starts with founders, sales and *customer feedback*', 'info', cue('ch8_a2', 'feedback')),
    n('*MCPs* give Claude the context first', 'good', cue('ch8_a2', 'MCPs')),
    n('*Spec-driven design*: specs name every file and change', 'good', cue('ch8_a2', 'spec -driven')),
    n('Every PR is *reviewed and tested by a human*', 'good', cue('ch8_a2', 'manually reviewed'))])
q(t('ch8_q3'), t('ch8_breakdown'), 'Where exactly does the *coding agent* come in?')
notes(t('ch8_a3'), t('ch8_breakdown'), [
    n('AI drafts the architecture doc, *humans review every step*', 'good', cue('ch8_a3', 'review it')),
    n('Big model writes the specs, *a smaller model builds*', 'good', cue('ch8_a3', 'smaller model.', end=True)),
    n('CI/CD + integration tests before production', 'good', cue('ch8_a4', 'integrated testing')),
    n('Missing: *one number*. Cycle time? Bugs? PRs per week?', 'bad', cue('ch8_a4', 'production after that.', end=True))])
b = seg('ch8_breakdown')
dim(b['s'], b['e'])
add({'type': 'breakdown', 's': b['s'], 'e': b['e'], 'y': 0.5, 'kicker': 'Breakdown · chapter 08', 'title': 'From PRD to production',
     'blocks': [{'kicker': 'What I answered', 'tone': 'good', 'at': round(b['s'] + 0.5, 2), 'steps': [
         {'text': 'PRD'}, {'text': 'Architecture doc', 'sub': 'AI drafts, humans review'}, {'text': 'Specs', 'sub': 'Claude Code'},
         {'text': 'Build', 'sub': 'smaller model'}, {'text': 'PR review'}, {'text': 'CI/CD'}, {'text': 'Prod'}]}],
     'grade': {'value': 'A-', 'at': round(b['s'] + 6.0, 2)}, 'lesson': {'text': 'Add one number: how much faster did you ship?', 'at': round(b['s'] + 7.5, 2)}})
grade_at('AI flow', 'A-', round(b['s'] + 6.0, 2))

# ---- ch9 team + next role --------------------------------------------------------------------------------------------
q(t('ch9_q1'), t('ch9_q2'), "What's the *size* of your tech team?")
notes(t('ch9_a1'), t('ch9_q2'), [n('10 in tech, 20 overall, *all on AWS*', 'info', cue('ch9_a1', 'tech team.', end=True))], h=200)
q(t('ch9_q2'), t('ch9_a2', 'e'), 'What change are you looking for *in your next role*?')
notes(t('ch9_a2'), t('ch9_a2', 'e'), [
    n("Honest: *I don't want to be the most senior person*", 'good', cue('ch9_a2', 'most senior')),
    n('Wants *product ownership*, cross-functional', 'good', cue('ch9_a2', 'cross -functional')),
    n("Add what you'll *bring*: hands-on AI-first delivery", 'idea', cue('ch9_a2', 'looking at.', end=True))])
grade_at('Next role', 'B+', t('ch9_a2', 'e', 0.3))
stamp(t('ch9_a2', 'e'), t('ch9_a2', 'e', 3.0), 'B+', 'Next role', "Say what you want, *and what you'll bring.*")

# ---- ch10 reverse interview ------------------------------------------------------------------------------------------
chapter(t('ch9_a2', 'e', 3.0), 10, 'The *goldmine*', 'My turn to ask: how an AI-first company actually runs', dur=3.0)
q(t('ch9_a2', 'e', 6.0), t('ch10_sq2'), 'Vague problem → delivery: *how does it work in your team?*', label='Sachin asks', color='#C8F73E')
notes(t('ch10_pods'), t('ch10_sq2'), [
    n('Work happens in *pods* of 1 to 7 people', 'idea', cue('ch10_pods', 'set of')),
    n('A pod forms for one problem and *dissolves when it is solved*', 'idea', cue('ch10_pods', 'dissolved')),
    n("*We don't count PRs or releases.* Only business outcomes", 'idea', cue('ch10_pods', "we don't measure")),
    n('Example: a pod owns *+5% conversion*', 'info', cue('ch10_pods', 'took example'))], title='How they work')
q(t('ch10_sq2'), t('ch10_close1'), 'How much of development is *AI*, and how is it managed?', label='Sachin asks', color='#C8F73E')
notes(t('ch10_ai1'), t('ch10_agents'), [
    n('*$500/month AI budget* per engineer, by default', 'idea', cue('ch10_ai1', '$500')),
    n('Heavy projects can ask for *a higher plan*', 'info', cue('ch10_ai1', 'higher plan')),
    n("Pick the AI's seniority: *research assistant → staff engineer*", 'idea', cue('ch10_ai1', 'staff engineer')),
    n('Big tech specs go to a *tech council* (staff engineers + EMs)', 'info', cue('ch10_ai2', 'staff engineers')),
    n('“Coding has become *a commodity*”', 'idea', cue('ch10_ai2', 'commodity'))], title='How they use AI', size=32)
notes(t('ch10_agents'), t('ch10_close1'), [
    n('An agent explores the product in Chrome: *top friction points + bugs*', 'idea', cue('ch10_agents', 'friction')),
    n('Every engineer builds *their own harness*', 'info', cue('ch10_agents', 'customized harness')),
    n('Scheduled agents send *weekly metric reports*', 'idea', cue('ch10_agents', 'weekly report')),
    n('A *security agent* checks the system every 3 hours', 'idea', cue('ch10_agents', 'three hours'))], title='Agents in production', size=32)
b = seg('ch10_goldmine')
dim(b['s'], b['e'])
add({'type': 'breakdown', 's': b['s'], 'e': b['e'], 'y': 0.52, 'kicker': 'Steal this · chapter 10', 'title': 'Run your team like this',
     'blocks': [{'kicker': '1 · Outcomes', 'tone': 'better', 'at': round(b['s'] + 0.6, 2), 'text': 'Give every pod *one business outcome*, not a feature list.'},
                {'kicker': '2 · AI budget', 'tone': 'better', 'at': round(b['s'] + 3.6, 2), 'text': 'Budget AI like any tool: *a default per engineer*, more on request.'},
                {'kicker': '3 · Agents', 'tone': 'better', 'at': round(b['s'] + 6.6, 2), 'text': 'Automate the boring checks: *weekly metrics, product friction, system health*.'}],
     'lesson': {'text': 'Outcomes over output.', 'at': round(b['s'] + 10.0, 2)}})

# ---- ch11 after the call ---------------------------------------------------------------------------------------------
chapter(t('ch11_a'), 11, 'After the *call*', 'Unedited, in Hinglish (English subtitles)', dur=3.5)
notes(t('ch11_a', off=3.5), t('ch11_a', 'e'), [n('Next: the *system design round* at 4:30', 'info', cue('ch11_a', 'system design round'))], y=0.3, h=200)
add({'type': 'stat', 's': cue('ch11_a', 'Offer ratio'), 'e': t('ch11_b', 'e'), 'x': 0.672, 'y': 0.55, 'scale': 1.2,
     'kicker': 'THE REAL NUMBERS', 'value': '≈550 → ≈20', 'label': 'INTERVIEWS → OFFERS', 'sub': 'my rough count'})
notes(t('ch11_c'), t('ch11_d', 'e'), [n('Applies the normal way: *an updated resume + Naukri*', 'info', cue('ch11_c', 'updated the resume'))], y=0.5, h=200)

# ---- report card + end screen ----------------------------------------------------------------------------------------
r = seg('report')
dim(r['s'], r['e'], w=1920, strength=0.95)
add({'type': 'report', 's': r['s'], 'e': r['e'], 'y': 0.5, 'kicker': 'Interview replay #01 · report card', 'title': 'The final grades',
     'grades': [{'label': g['label'], 'g': g['g']} for g in GRADES], 'at': round(r['s'] + 0.6, 2), 'stagger': 0.35,
     'overall': {'g': 'B-', 'at': round(r['s'] + 4.2, 2)},
     'fixes': [{'text': 'Answer the *goal and the metric* first', 'at': round(r['s'] + 6.0, 2)},
               {'text': '*Diagnose* before you solve', 'at': round(r['s'] + 7.4, 2)},
               {'text': 'Know the *money number* of everything you build', 'at': round(r['s'] + 8.8, 2)}]})
e = seg('endscreen')
add({'type': 'endscreen', 's': e['s'], 'e': e['e'], 'kicker': 'Next episode', 'title': 'Round 2: *system design*',
     'sub': "Same week, same me. Let's see if I do better."})

# one HUD per chapter, all showing every grade as it lands
CH = [('ch1_q', 'CH 01 · Intro', 'The 30-second intro'), ('ch2_q1', 'CH 02 · Stack & role', 'Stack and ownership'),
      ('ch3_q', 'CH 03 · The alerting system', 'Did it work?'), ('ch4_q1', 'CH 04 · Returns at Sara', 'The money problem in one line'),
      ('ch5_q1', 'CH 05 · Proving ROI', 'Show me the dollars'), ('ch6_q', 'CH 06 · The product case', 'Stuck at 20%'),
      ('ch7_q', 'CH 07 · Metrics', 'Primary vs guardrail'), ('ch8_q1', 'CH 08 · AI workflow', 'From PRD to production'),
      ('ch9_q1', 'CH 09 · Next role', 'What do you want next?'), ('ch10_q0', 'CH 10 · Reverse interview', 'How an AI-first company runs'),
      ('ch11_a', 'CH 11 · After the call', 'The real numbers')]
for k, (lab, chap, title) in enumerate(CH):
    s = t(lab)
    e_ = t(CH[k + 1][0]) if k + 1 < len(CH) else t('report')
    add({'type': 'hud', 's': s, 'e': e_, 'chapter': chap, 'title': title, 'slots': 9, 'grades': GRADES})

plan = {
    'meta': {'title': 'Interview Replay #01: I recorded my interview, then graded every answer',
             'handle': '@theboringfounder',
             'notes': 'Long-form 16:9. assemble.py (EDL) -> make_captions.py -> build_plan.py. Blueprint: '
                      'work/yt_growth_2027/interview-breakdown-01-blueprint.md. Interviewer anonymous (company + unit names cut). '
                      'Text-only breakdowns.'},
    'theme': 'tech', 'width': 1920, 'height': 1080, 'fps': 30, 'tail': 0,
    'source': {'video': 'work/interview_replay_01/video.mp4', 'size': [1080, 1920],
               'panel': 'radial-gradient(110% 80% at 70% 10%, #1a1c21 0%, #0b0c0e 65%)', 'anchorY': 0.28,
               'frame': {'border': 0, 'radius': 28, 'tape': False, 'eye': 0.3,
                         'keys': [{'t': 0, 'x': 0.19, 'y': 0.5, 'w': 640, 'h': 1000, 'rot': 0, 'zoom': 1}]}},
    'voice': 'work/interview_replay_01/voice.wav', 'zooms': [], 'progressBar': False,
    'music': {'name': 'lofi_sweet_september', 'gain_db': -24},
    'captions': {'file': 'captions.txt', 'style': 'minimal', 'upper': False, 'size': 36, 'weight': 600, 'active': 'none',
                 'x': 0.672, 'w': 1140, 'y': 0.905, 'align': 'left',
                 'speakers': {'I': {'label': 'Interviewer', 'color': '#8FB4FF'}, 'S': {'label': 'Sachin', 'color': '#FFFFFF'}}},
    'overlays': ov,
}
(HERE / 'plan.json').write_text(json.dumps(plan, indent=1, ensure_ascii=False))
print(f'plan.json: {len(ov)} overlays, grades: ' + ' '.join(f"{g['label']}={g['g']}" for g in GRADES))
