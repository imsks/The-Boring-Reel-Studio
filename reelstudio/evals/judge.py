"""Judging the reels: a blind LLM judge (golden + candidate sheets stacked in one image, no model names, sent from a
temp folder without AGENTS.md; six criteria 1-10, evals/judge_prompt.md) and a blind human rating (1-5)."""
from __future__ import annotations

import csv
import getpass
import hashlib
import json
import random
import shutil
import statistics
import subprocess
import tempfile
import uuid
from pathlib import Path
from string import Template

from .. import media, tokens
from ..studio import ROOT, ReelError
from .runs import CASES, EVALS, RATINGS, RUNS, all_runs, config, copilot_ask, load, load_case, load_run, now, save, session_log

# --- LLM judge -------------------------------------------------------------------------------------------------------

def caption_timeline(d: Path) -> str:
    chunks = (load(d / 'edit.json').get('captions') or {}).get('chunks', []) if (d / 'edit.json').exists() else []
    return '\n'.join(f'{c["s"]:5.1f} | {" ".join(w["w"] for w in c["words"])}' for c in chunks[:150]) or '(no captions)'


def reply_json(stdout: str):
    """Last assistant message of a JSON-lines agent run, parsed as the judge's JSON verdict -> (verdict, text)."""
    text = ''
    for line in stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('type') == 'assistant.message' and (e.get('data') or {}).get('content'):
            text = e['data']['content']
    try:
        return json.loads(text[text.index('{'):text.rindex('}') + 1]), text
    except ValueError:
        return None, text


def judge(run_id: str | None, every: bool = False, force: bool = False, model: str | None = None) -> None:
    from .report import publish

    cfg = config()
    model, template = model or cfg['judge_model'], Template((EVALS / 'judge_prompt.md').read_text())
    if not (run_id or every):
        raise ReelError('give a run id or --all')
    for rid in [r['run_id'] for r in all_runs()] if every else [run_id]:
        d, run = RUNS / rid, load_run(rid)
        if every and (d / 'judge.json').exists() and not force:
            continue
        case, golden = load_case(run['case']), CASES / run['case'] / 'golden.jpg'
        if not (d / 'final_sheet.jpg').exists() or not golden.exists():
            print(f'{rid}: nothing to judge (no final render or no golden sheet)')
            continue
        sid = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as td:  # outside the repo: no AGENTS.md, no model names in sight
            img = Path(td) / 'sheets.jpg'
            media.ffmpeg('-i', golden, '-i', d / 'final_sheet.jpg', '-filter_complex',
                         '[0]scale=1600:-2[a];[1]scale=1600:-2[b];[a][b]vstack=inputs=2', '-q:v', '3', img)
            prompt = template.safe_substitute(seconds=f'{case["end"] - case["start"]:.0f}', captions=caption_timeline(d))
            try:
                out = copilot_ask(prompt, img, model, sid, Path(td), 900)
            except subprocess.TimeoutExpired:
                print(f'{rid}: the judge took over 15 min - skipped')
                continue
        verdict, text = reply_json(out)
        crit = {k: v for k, v in ((verdict or {}).get('criteria') or {}).items()
                if isinstance(v, dict) and isinstance(v.get('score'), (int, float))}
        if not crit:
            print(f'{rid}: the judge gave no usable verdict: {(text or out or "no output")[:300]}')
            continue
        events = session_log(sid)
        usd = tokens.totals(tokens.price_missing(tokens.copilot_events(events)[1], 'copilot'))['usd'] if events.exists() else None
        result = {'model': model, 'session_id': sid, 'judged_at': now(), 'criteria': crit,
                  'score': round(10 * statistics.mean(v['score'] for v in crit.values()), 1),
                  'summary': verdict.get('summary'), 'usd': usd, 'self_judged': model == run['model'],
                  'prompt_sha': hashlib.sha256(template.template.encode()).hexdigest()[:12]}
        save(d / 'judge.json', result)
        print(f'{rid}: {model} judged {result["score"]}/100 ({tokens.dollars(usd)})')
    publish()


# --- human rating ----------------------------------------------------------------------------------------------------

def rate(case_id: str, rater: str | None = None) -> None:
    from .report import publish

    rater = rater or subprocess.run(['git', 'config', 'user.name'], cwd=ROOT, capture_output=True,
                                    text=True).stdout.strip() or getpass.getuser()
    done = set()
    if RATINGS.exists():
        with RATINGS.open() as f:
            done = {(r['run_id'], r['rater']) for r in csv.DictReader(f)}
    todo = [r for r in all_runs() if r['case'] == case_id and (RUNS / r['run_id'] / 'reel.mp4').exists()
            and (r['run_id'], rater) not in done]
    if not todo:
        raise ReelError(f'no unrated reels of {case_id} for {rater}')
    random.shuffle(todo)
    new = not RATINGS.exists()
    print(f'{len(todo)} reel(s) of {case_id} in random order, names hidden. Score each 1 (bad) to 5 (would post it); '
          'enter skips.')
    with tempfile.TemporaryDirectory() as td, RATINGS.open('a', newline='') as f:
        w = csv.DictWriter(f, ['run_id', 'rater', 'score', 'note', 'rated_at'])
        if new:
            w.writeheader()
        for i, r in enumerate(todo):
            clip = Path(td) / f'{chr(65 + i % 26)}{i // 26 or ""}.mp4'
            shutil.copy(RUNS / r['run_id'] / 'reel.mp4', clip)
            media.open_file(clip)
            s = input(f'reel {clip.stem}: score 1-5: ').strip()
            if s not in {'1', '2', '3', '4', '5'}:
                print('skipped')
                continue
            w.writerow({'run_id': r['run_id'], 'rater': rater, 'score': s, 'note': input('note (optional): ').strip(),
                        'rated_at': now()})
            f.flush()
    publish()
