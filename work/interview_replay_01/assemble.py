"""Assemble the Interview Replay #01 pilot from the raw recording.

EDL rows: ("clip", first_word, last_word, speaker, label) cut by word index from work/interview_breakdown_01/words.json,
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

EDL = [
    # cold open
    ('clip', 4682, 4699, 'I', 'co_budget'),          # "each one has by default $500 plan ... on Claude subscription"
    ('clip', 5005, 5012, 'I', 'co_commodity'),       # "Coding has become a commodity kind of thing."
    ('clip', 5015, 5039, 'I', 'co_buy'),             # "why put human energy ... that you can buy with money"
    ('clip', 2094, 2105, 'I', 'co_flat'),            # "flattened for two quarters at the 20% only"
    ('clip', 2152, 2162, 'I', 'co_what'),            # "So what do you do in order to make it happen?"
    ('clip', 2190, 2221, 'S', 'co_answer'),          # "So just have to increase the subscriptions ... expand the market"
    ('freeze', 3.0, 'co_grade'),                     # "This answer got a C"
    ('freeze', 6.5, 'title'),                        # title + how to watch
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
]


def run(*a):
    subprocess.run([str(x) for x in a], check=True, capture_output=True)


def duration(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                         capture_output=True, text=True).stdout
    return float(out)


def main():
    parts, timeline, words, t, last_src = [], [], [], 0.0, 0.0
    tmp = HERE / 'parts'
    tmp.mkdir(exist_ok=True)
    enc = ['-r', 30, '-c:v', 'libx264', '-preset', 'fast', '-crf', 14, '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-ar', 48000, '-ac', 1, '-b:a', '160k']
    for n, row in enumerate(EDL):
        out = tmp / f'{n:02d}.mp4'
        if row[0] == 'clip':
            _, i0, i1, spk, label = row
            s = max(0.0, WORDS[i0]['s'] - PAD0)
            e = WORDS[i1]['e'] + PAD1
            run('ffmpeg', '-y', '-ss', f'{s:.3f}', '-to', f'{e:.3f}', '-i', SRC, '-vf', 'fps=30', *enc, out)
            for w in WORDS[i0:i1 + 1]:
                words.append({'w': w['w'], 's': round(t + w['s'] - s, 3), 'e': round(t + w['e'] - s, 3), 'spk': spk,
                              'src': w['i']})
            last_src = e - 0.05
        else:
            _, dur, label = row
            frame = tmp / f'{n:02d}.png'
            run('ffmpeg', '-y', '-ss', f'{last_src:.3f}', '-i', SRC, '-frames:v', 1, frame)
            run('ffmpeg', '-y', '-loop', 1, '-t', dur, '-i', frame, '-f', 'lavfi', '-t', dur, '-i',
                'anullsrc=r=48000:cl=mono', '-vf', 'fps=30', '-shortest', *enc, out)
        real = duration(out)
        timeline.append({'label': label, 'kind': row[0], 's': round(t, 3), 'e': round(t + real, 3)})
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
