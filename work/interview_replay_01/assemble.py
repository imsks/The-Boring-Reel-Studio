"""Assemble Interview Replay #01 from the raw recording.

EDL rows: ("clip", first, last, speaker, label): a word index or a quoted phrase in work/interview_breakdown_01/words.json
(phrases are searched in order, from the end of the previous chapter clip),
or ("freeze", seconds, label) = hold the previous frame, silent (pause / breakdown / title moments).
Writes assembled.mp4 (30 fps) + edl.json (segment timeline) + words.remap.json (words on the new timeline, each
tagged with its speaker: "I" interviewer, "S" Sachin).
    python3 work/interview_replay_01/assemble.py
"""
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).parent
SRC = HERE.parent / 'raw_downloads' / 'ig-DgcCJWrE0SZ.mp4'
WORDS = json.loads((HERE.parent / 'interview_breakdown_01' / 'words.json').read_text())
PAD0, PAD1 = 0.12, 0.22
GAP, KEEP = 0.7, 0.3  # word gaps above GAP s are cut down to KEEP s

EDL = [
    # cold open
    ('clip', 4682, 4699, 'I', 'co_budget'),          # "each one has by default $500 plan ... on Claude subscription"
    ('clip', 5005, 5012, 'I', 'co_commodity'),       # "Coding has become a commodity kind of thing."
    ('clip', 5015, 5039, 'I', 'co_buy'),             # "why put human energy ... that you can buy with money"
    ('clip', 2094, 2105, 'I', 'co_flat'),            # "flattened for two quarters at the 20% only"
    ('clip', 2152, 2162, 'I', 'co_what'),            # "So what do you do in order to make it happen?"
    ('clip', 2190, 2221, 'S', 'co_answer'),          # "So just have to increase the subscriptions ... expand the market"
    ('freeze', 3.0, 'co_grade'),
    ('freeze', 6.5, 'title'),
    # ch1 intro
    ('clip', 307, 321, 'I', 'ch1_q'),
    ('clip', 322, 452, 'S', 'ch1_a'),
    # ch2 stack + role
    ('clip', 454, 467, 'I', 'ch2_q1'),
    ('clip', 468, 473, 'S', 'ch2_a1'),
    ('clip', 474, 479, 'I', 'ch2_q2'),
    ('clip', 480, 525, 'S', 'ch2_a2'),
    ('clip', 531, 550, 'I', 'ch2_q3'),
    ('clip', 551, 650, 'S', 'ch2_a3'),
    # ch3 alerting system
    ('clip', 656, 717, 'I', 'ch3_q'),
    ('freeze', 5.0, 'ch3_pause'),
    ('clip', 718, 1097, 'S', 'ch3_a'),
    ('freeze', 18.0, 'ch3_breakdown'),
    # ch4 Sara: returns
    ('clip', 'So, any product', 'B2C or?', 'I', 'ch4_q1'),
    ('clip', 'It was B2,', 'B2C actually.', 'S', 'ch4_a1'),
    ('clip', 'So how does, can', 'core logic?', 'I', 'ch4_q2'),
    ('clip', 'So the problem statement', 'one way to', 'S', 'ch4_a2'),
    ('clip', 'What we do in', 'return this product.', 'I', 'ch4_q3'),
    ('clip', 'We would be flagging', 'Like Shopify.', 'S', 'ch4_a3'),
    # ch5 ROI
    ('clip', 'How do we track a metric?', 'you are tracking for?', 'I', 'ch5_q1'),
    ('clip', 'Yeah, so in product side', 'at the same time.', 'S', 'ch5_a1'),
    ('clip', 'Can we... How we show', 'money part of it.', 'I', 'ch5_q2'),
    ('freeze', 5.0, 'ch5_pause'),
    ('clip', 'Right, of course. Of course.', 'streamlined in there.', 'S', 'ch5_a2'),
    ('freeze', 20.0, 'ch5_breakdown'),
    # ch6 product case
    ('clip', 'So Assume, like, you built', 'make it happen?', 'I', 'ch6_q'),
    ('clip', 'Is this a tech question', 'a general...', 'S', 'ch6_clarify'),
    ('clip', 'Product side. Product side.', 'Product side. Product side.', 'I', 'ch6_q2'),
    ('freeze', 6.0, 'ch6_pause'),
    ('clip', 'So just have to increase', 'bring more users.', 'S', 'ch6_a1'),
    ('clip', 'One subscription for your platform.', 'One subscription for your platform.', 'I', 'ch6_q3'),
    ('clip', 'Yeah, one subscription', 'deal with it.', 'S', 'ch6_a2'),
    ('freeze', 24.0, 'ch6_breakdown'),
    # ch7 metrics
    ('clip', 'Metric, can you elaborate', 'your uptake number.', 'I', 'ch7_q'),
    ('clip', 'Yeah, from the product management', 'product matrix we have.', 'S', 'ch7_a'),
    ('freeze', 14.0, 'ch7_breakdown'),
    # ch8 AI workflow
    ('clip', "You're using any agentic", 'or something, Claude?', 'I', 'ch8_q1'),
    ('clip', 'Yeah, I use Claude Code.', 'Gemini for that.', 'S', 'ch8_a1'),
    ('clip', 'So how is it', "that's how you follow it.", 'I', 'ch8_q2'),
    ('clip', "So, let's say, I'm assuming", 'move ahead with that.', 'S', 'ch8_a2'),
    ('clip', 'How does your coding agent', 'Which step you take from?', 'I', 'ch8_q3'),
    ('clip', 'Yeah, so there are', 'a smaller model.', 'S', 'ch8_a3'),     # cut: "You know, maybe Opus 5 or maybe lower."
    ('clip', 'And then it can be', 'production after that.', 'S', 'ch8_a4'),
    ('freeze', 12.0, 'ch8_breakdown'),
    # ch9 team + next role (audio drop cut)
    ('clip', 'What is the size of your tech', 'team right now?', 'I', 'ch9_q1'),
    ('clip', 'Currently we are dealing', '10 people in tech team.', 'S', 'ch9_a1'),
    ('clip', 'So, this has been like a three year', 'in the next role.', 'I', 'ch9_q2'),
    ('clip', 'Yeah. So in the next role,', 'would be looking at.', 'S', 'ch9_a2'),
    # ch10 reverse interview (company description + unit name cut: interviewer stays anonymous)
    ('clip', "That's all from my end.", 'I can take them.', 'I', 'ch10_q0'),
    ('clip', 'Sure. You can tell me', 'currently in your team?', 'S', 'ch10_sq1'),
    ('clip', 'How we work is.', 'this is like how we work.', 'I', 'ch10_pods'),
    ('clip', 'Makes sense. And then it is planned', 'by the entire team.', 'S', 'ch10_sq2'),
    ('clip', 'So each one like has', 'tech council as well', 'I', 'ch10_ai1'),
    ('clip', 'So tech council. So they are', 'buy with money.', 'I', 'ch10_ai2'),
    ('clip', 'Assume your website', 'So we are using it.', 'I', 'ch10_agents'),
    ('clip', 'Right. I think it is.', 'actually inside.', 'S', 'ch10_close1'),
    ('clip', 'Okay, cool. So just give us', 'back on the feedback.', 'I', 'ch10_close2'),
    ('clip', 'Sure. Sure. Thank you so much.', 'Have a good day.', 'S', 'ch10_close3'),
    ('freeze', 16.0, 'ch10_goldmine'),
    # ch11 after the call (company details cut)
    ('clip', 'I have an interview at', "That's how it is.", 'S', 'ch11_a'),
    ('clip', 'I am not automating anything.', 'not doing any of that.', 'S', 'ch11_b'),
    ('clip', 'How are you applying for PM roles?', 'call to come.', 'S', 'ch11_c'),
    ('clip', 'Anyways, thank you so much', 'Bye -bye.', 'S', 'ch11_d'),
    ('freeze', 14.0, 'report'),
    ('freeze', 12.0, 'endscreen'),
]


def run(*a):
    subprocess.run([str(x) for x in a], check=True, capture_output=True)


def duration(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                         capture_output=True, text=True).stdout
    return float(out)


def _norm(x):
    import re
    return re.sub(r'[^a-z0-9$%]', '', x.lower())


TOKS = [_norm(w['w']) for w in WORDS]


def locate(ref, after, last=False):
    """int = a word index; str = a phrase, searched from `after`; returns its first (or last) word index."""
    if isinstance(ref, int):
        return ref
    p = [_norm(t) for t in ref.split() if _norm(t)]
    for i in range(after, len(TOKS) - len(p) + 1):
        if TOKS[i:i + len(p)] == p:
            return i + len(p) - 1 if last else i
    raise SystemExit(f'phrase not found after word {after}: {ref!r}')


def main():
    parts, timeline, words, t, last_src, cursor = [], [], [], 0.0, 0.0, 300
    tmp = HERE / 'parts'
    tmp.mkdir(exist_ok=True)
    enc = ['-r', 30, '-c:v', 'libx264', '-preset', 'fast', '-crf', 14, '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-ar', 48000, '-ac', 1, '-b:a', '160k']
    for n, row in enumerate(EDL):
        out = tmp / f'{n:02d}.mp4'
        if row[0] == 'clip':
            _, i0, i1, spk, label = row
            i0 = locate(i0, cursor)
            i1 = locate(i1, i0, last=True)
            cursor = i1 + 1 if label.startswith('ch') else cursor
            s = max(0.0, WORDS[i0]['s'] - PAD0)
            e = WORDS[i1]['e'] + PAD1
            # tighten: silences longer than GAP between words shrink to ~KEEP (pieces are relative to s)
            pieces, p0 = [], 0.0
            for a_, b_ in zip(WORDS[i0:i1], WORDS[i0 + 1:i1 + 1]):
                if b_['s'] - a_['e'] > GAP:
                    pieces.append((p0, a_['e'] + KEEP / 2 - s))
                    p0 = b_['s'] - KEEP / 2 - s
            pieces.append((p0, e - s))
            expr = '+'.join(f'between(t,{x:.3f},{y:.3f})' for x, y in pieces)
            run('ffmpeg', '-y', '-ss', f'{s:.3f}', '-to', f'{e:.3f}', '-i', SRC, '-vf',
                f"select='{expr}',setpts=N/FRAME_RATE/TB,fps=30", '-af', f"aselect='{expr}',asetpts=N/SR/TB", *enc, out)

            def shift(x):  # source time -> time inside the tightened clip
                rel, acc = x - s, 0.0
                for ps, pe in pieces:
                    if rel <= pe:
                        return acc + max(0.0, rel - ps)
                    acc += pe - ps
                return acc
            for w in WORDS[i0:i1 + 1]:
                words.append({'w': w['w'], 's': round(t + shift(w['s']), 3), 'e': round(t + shift(w['e']), 3), 'spk': spk,
                              'src': w['i']})
            last_src = e - 0.05
        else:
            _, dur, label = row
            frame = tmp / f'{n:02d}.png'
            run('ffmpeg', '-y', '-ss', f'{last_src:.3f}', '-i', SRC, '-frames:v', 1, frame)
            run('ffmpeg', '-y', '-loop', 1, '-t', dur, '-i', frame, '-f', 'lavfi', '-t', dur, '-i',
                'anullsrc=r=48000:cl=mono', '-vf', 'fps=30', '-shortest', *enc, out)
        real = duration(out)
        timeline.append({'label': label, 'kind': row[0], 's': round(t, 3), 'e': round(t + real, 3),
                         **({'w0': len(words) - (i1 - i0 + 1), 'w1': len(words) - 1} if row[0] == 'clip' else {})})
        t += real
        parts.append(out)
    (tmp / 'list.txt').write_text(''.join(f"file '{p.name}'\n" for p in parts))
    run('ffmpeg', '-y', '-f', 'concat', '-safe', 0, '-i', tmp / 'list.txt', '-c', 'copy', HERE / 'assembled.mp4')
    for i, w in enumerate(words):
        w['i'] = i
    (HERE / 'edl.json').write_text(json.dumps(timeline, indent=1))
    (HERE / 'words.remap.json').write_text(json.dumps(words))
    print(f'assembled.mp4 {t:.2f}s, {len(words)} words, {len(timeline)} segments')
    for seg in timeline:
        print(f"  {seg['s']:7.2f}-{seg['e']:7.2f}  {seg['kind']:6s} {seg['label']}")


if __name__ == '__main__':
    main()
