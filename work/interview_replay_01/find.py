"""find.py "phrase" [...]: word indices of a phrase in the raw transcript (work/interview_breakdown_01/words.json)."""
import json, re, sys
from pathlib import Path
W = json.loads((Path(__file__).parent.parent / 'interview_breakdown_01' / 'words.json').read_text())
norm = lambda s: re.sub(r'[^a-z0-9$%]', '', s.lower())
toks = [norm(w['w']) for w in W]
def find(phrase, after=0):
    p = [norm(x) for x in phrase.split() if norm(x)]
    return [i for i in range(after, len(toks) - len(p) + 1) if toks[i:i + len(p)] == p]
if __name__ == '__main__':
    for ph in sys.argv[1:]:
        hits = find(ph)
        ctx = lambda i: ' '.join(w['w'] for w in W[max(0, i - 4):i + 10])
        print(f'{ph!r}: ' + (' | '.join(f"{i}@{W[i]['s']:.1f} «{ctx(i)}»" for i in hits[:3]) or 'NOT FOUND'))
