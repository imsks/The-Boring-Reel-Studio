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
words = json.loads((HERE / 'words.json').read_text())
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
lines = []
for c in merged:
    text = ' '.join(x['txt'] for x in c if x['txt'])
    if text:
        lines.append(f"{c[0]['i']}-{c[-1]['i']} | [{c[0]['spk']}] {text}")
(HERE / 'captions.txt').write_text('\n'.join(lines) + '\n')
print(len(lines), 'chunks')
