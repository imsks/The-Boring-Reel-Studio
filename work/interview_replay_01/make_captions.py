"""words.json (speaker-tagged) -> captions.txt: "[I]"/"[S]" chunks of <= 8 words, split at speaker turns, pauses and
sentence ends. FIX = display text per word index ('' drops the word); each fix was checked against YouTube's captions."""
import json
from pathlib import Path

HERE = Path(__file__).parent
FIX = {
    60: '20%', 61: '',
    149: "I'm", 150: '', 151: 'leading', 152: 'a team',
    203: 'with', 221: 'micro-frontend', 222: '',
    258: 'backend', 259: '', 261: 'frontend,', 262: '', 263: 'or', 264: '',
    288: 'side,', 289: "I've", 290: 'built',
    562: 'their', 563: 'energy', 566: 'about', 567: 'a', 568: 'stock.',
    693: 'custom—', 769: '', 770: '0.5', 798: '', 829: 'involved', 840: 'involved',
}
# text fixes on finished chunks (ASR slips, checked against the YouTube captions)
TEXT_FIX = [('Sara is B2C or?', 'Sara B2C, or...?'), ('B2, B2C', 'B2B2C'), ('matrix', 'metrics'), ('uptake', 'uptick'),
            ('DC platform', 'DSA platform'), ('Azim', 'assume'), ('shipping cord', 'shipping cost'), ('in the lake,', ''),
            ('there are spots', 'there are pods'), ('In each part', 'In each pod'), ('Pakak skills', 'skills'),
            ('lot codes', 'Claude Code'), ('from the cloud', 'from Claude'), ('Finsoft AI', 'Finsoft'), ('tech -spack', 'tech spec'),
            ('What needs to be', 'what needs to be'), ('So, what\'s my trick?', '')]
BACKCHANNEL = {'right', 'okay', 'yeah', 'mhm', 'hm', 'hmm', 'sure', 'of course', 'yes', 'ah', 'huh', 'makes sense'}
# English subtitles for the Hinglish after-call chat (from the YouTube Hindi captions), spread over each clip's words
OVERRIDE = {
    'ch11_a': ['I have another interview at 4:30.', "That one's the system design round.", "It'll be more interesting —",
               'system design always is.', 'Offer conversion is usually really bad.', "It's never like: 500 interviews,",
               "so you'll get 50 offers.", "You won't get 50.", "If I've given ~550 interviews,", "I'd have got maybe 20.",
               "That's how it is."],
    'ch11_c': ['“How are you applying for PM roles?”', 'Just normally. I update my resume,', 'apply on Naukri, and the calls come.',
               'Even today I got a call', 'for a product management role.'],
}
words = json.loads((HERE / 'words.json').read_text())
edl = json.loads((HERE / 'edl.json').read_text())
override_at = {seg['w0']: seg for seg in edl if seg.get('label') in OVERRIDE}
chunks, cur = [], []
for w in words:
    txt = FIX.get(w['i'], w['w'])
    if cur and (w['spk'] != cur[-1]['spk'] or w['s'] - cur[-1]['e'] > 0.9):
        chunks.append(cur)
        cur = []
    cur.append({**w, 'txt': txt})
    shown = [c for c in cur if c['txt']]
    if (txt.endswith(('.', '?', '!')) and len(shown) >= 3) or len(shown) >= 8 or (txt.endswith(',') and len(shown) >= 5):
        chunks.append(cur)
        cur = []
if cur:
    chunks.append(cur)
merged = []
for c in chunks:  # a 1-2 word tail joins the previous chunk of the same speaker
    if merged and merged[-1][-1]['spk'] == c[0]['spk'] and len([x for x in c if x['txt']]) <= 2 \
            and len([x for x in merged[-1] if x['txt']]) <= 7 and c[0]['s'] - merged[-1][-1]['e'] < 0.6:
        merged[-1] += c
    else:
        merged.append(c)
lines, skip_to = [], -1
for c in merged:
    if c[0]['i'] <= skip_to:
        continue
    seg = next((v for k, v in override_at.items() if v['w0'] <= c[0]['i'] <= v['w1']), None)
    if seg:  # replace the whole clip with its hand-written English lines
        texts, n = OVERRIDE[seg['label']], seg['w1'] - seg['w0'] + 1
        for k, txt in enumerate(texts):
            a_, b_ = seg['w0'] + n * k // len(texts), seg['w0'] + n * (k + 1) // len(texts) - 1
            lines.append(f"{a_}-{max(a_, b_)} | [S] {txt}")
        skip_to = seg['w1']
        continue
    text = ' '.join(x['txt'] for x in c if x['txt'])
    for old, new in TEXT_FIX:
        text = text.replace(old, new)
    text = ' '.join(text.split())
    bare = {t.strip('.,?!').lower() for t in text.replace('Of course', 'of-course').split()}
    if not text or (len(text.split()) <= 3 and bare <= BACKCHANNEL | {'of-course'}):
        continue
    lines.append(f"{c[0]['i']}-{c[-1]['i']} | [{c[0]['spk']}] {text}")
(HERE / 'captions.txt').write_text('\n'.join(lines) + '\n')
print(len(lines), 'chunks')
