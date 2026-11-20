#!/usr/bin/env python3
"""Compare LLMs on the same reel edit in Copilot CLI: prepare, drive, collect, price and grade the runs.

  make eval-all                                         # every model in the Makefile's MODELS, then judge + report
  python3 tools/eval.py batch <case> --models a b c | --models all   # the same, any model list
  python3 tools/eval.py run <case> --model <model>      # one unattended run: scripted replies, then collect
  python3 tools/eval.py models [--ids]                  # Copilot models you can pick, with their prices
  python3 tools/eval.py start <case> --model <model>    # manual run: prints the command + replies to type
  python3 tools/eval.py collect <run> [--status aborted] [--output <name>]   # log, $ per call, files, score
  python3 tools/eval.py score <run> | --all | --project work/<p> --case <case>   # re-score / test the golden
  python3 tools/eval.py judge <run> | --all [--force] [--model <judge>]      # blind LLM judge of the sheets
  python3 tools/eval.py rate <case> [--rater <name>]    # blind 1-5 human rating of the reels
  python3 tools/eval.py report                          # evals/README.md, leaderboard.svg, report.html
  python3 tools/eval.py new-case <id> --from work/<approved project> --end-word 110 [--change "Change: ..."]

A run = one fresh Copilot CLI session (its id fixed up front) that edits evals/inputs/<case>.mp4 into
work/eval_<run>/; collect keeps what the report needs in evals/runs/<run>/. Formats and scoring: docs/TECHNICAL.md §13.
"""
import argparse
import csv
import getpass
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from string import Template

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eval_report  # noqa: E402
import eval_score  # noqa: E402
import prices  # noqa: E402
import tokens  # noqa: E402
from build_edit import label  # noqa: E402
from publish import THEME_STYLE, compact  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / 'evals'
CASES, RUNS, INPUTS, RATINGS = EVALS / 'cases', EVALS / 'runs', EVALS / 'inputs', EVALS / 'ratings.csv'
SESSIONS = Path(os.environ.get('COPILOT_HOME', Path.home() / '.copilot')) / 'session-state'
DEFAULT_CHANGE = 'Change: make the captions smaller and remove the progress bar'
# unattended runs approve every tool themselves, so destructive git and rm stay off and URLs stay unapproved
UNATTENDED = ['--allow-all-tools', '--no-ask-user'] + [
    f'--deny-tool=shell({c})' for c in ('git reset', 'git checkout', 'git clean', 'git stash', 'git restore',
                                        'git rebase', 'rm')]
VENV_PY = ROOT / '.venv' / 'bin' / 'python'
ARTIFACTS = ('plan.json', 'captions.txt', 'words.json', 'words.txt', 'meta.json', 'edit.json', 'sheet.jpg')
NOTES = ('session.compaction_complete', 'abort', 'session.error', 'session.model_change', 'subagent.started',
         'subagent.completed')
SECRETS = re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|'
                     r'xox[abprs]-[\w-]{10,}|AIza[\w-]{30,}|(?i:bearer)\s+[\w.~+/-]{16,}=*')
SECRET_KV = re.compile(r'(?i)\b(api[_-]?key|token|secret|password|passwd)(["\']?\s*[:=]\s*["\']?)([^\s"\',]{6,})')
BLOB = re.compile(r'[A-Za-z0-9+/]{400,}={0,2}')


def load(p):
    return json.loads(Path(p).read_text())


def save(p, data):
    Path(p).write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str) + '\n')


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def config():
    return load(EVALS / 'config.json')


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def redact(text, limit=None):
    """Log text safe to commit: home -> ~, keys and tokens masked, base64 blobs dropped, long text cut."""
    text = str(text or '').replace(str(Path.home()), '~')
    text = BLOB.sub('[binary data]', SECRET_KV.sub(lambda m: m.group(1) + m.group(2) + '[redacted]',
                                                    SECRETS.sub('[redacted]', text)))
    return text if limit is None or len(text) <= limit else text[:limit] + f' ... [+{len(text) - limit} chars]'


def load_case(case_id):
    if not (CASES / case_id / 'case.json').exists():
        sys.exit(f'no case {case_id!r} - see evals/cases/ or tools/eval.py new-case')
    return load(CASES / case_id / 'case.json')


def load_run(run_id):
    if not (RUNS / run_id / 'run.json').exists():
        sys.exit(f'no run {run_id!r} in evals/runs/')
    return load(RUNS / run_id / 'run.json')


def all_runs():
    return [load(p) for p in sorted(RUNS.glob('*/run.json'))]


def contact_sheet(video, out, start=0.0, end=None, every=3.0):
    cmd = [sys.executable, str(ROOT / 'tools' / 'contact_sheet.py'), str(video), '-o', str(out), '--start', str(start),
           '--every', str(every), '--cols', '8', '--width', '200']
    subprocess.run(cmd + (['--end', str(end)] if end is not None else []), check=True, stdout=subprocess.DEVNULL)


def copilot_version():
    try:
        out = subprocess.run(['copilot', '--version'], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'(\d+)\.(\d+)\.(\d+)', out)
    return tuple(map(int, m.groups())) if m else None


def find_example(project):
    idx = ROOT / 'examples' / 'README.md'
    m = re.search(rf'\[([\w-]+)\.mp4\][^\n]*work/{re.escape(project)}/', idx.read_text()) if idx.exists() else None
    return ROOT / 'examples' / f'{m.group(1)}.mp4' if m else None


def new_case(a):
    src = Path(a.source).resolve()
    words, meta = load(src / 'words.json'), load(src / 'meta.json')
    if meta.get('cuts'):
        sys.exit('that project was tightened (meta.json cuts) - pick one prepared without --tighten')
    end = round(words[a.end_word]['e'], 3) if a.end_word is not None else a.end
    if not end:
        sys.exit('give --end-word <index> or --end <seconds>')
    start = a.start
    subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_edit.py'), str(src)], check=True, stdout=subprocess.DEVNULL)
    edit, plan = load(src / 'edit.json'), eval_score.merged_plan(src / 'plan.json')
    keep = lambda t: start <= t < end - 0.05  # noqa: E731
    chunks = [c for c in edit['captions']['chunks'] if keep(c['s'])]
    must = []
    for c in chunks:  # highlighted phrases + spoken numbers = words the edit must get right
        phrase = []
        for w in c['words'] + [{'w': ''}]:
            if w.get('hl'):
                phrase.append(w['w'])
                continue
            if phrase:
                must.append(' '.join(phrase))
                phrase = []
            if re.search(r'\d', w['w']):
                must.append(w['w'])
    overlays = [o for o in edit['overlays'] if keep(o['s']) and o['type'] != 'flash']
    defaults = eval_score.renderer_defaults()
    centred = [o.get('y', defaults.get(o['type'], 0.25)) for o in overlays
               if o['type'] not in eval_score.FULLSCREEN and not eval_score.side(o)]
    cap_y = (edit.get('captions') or {}).get('y', 0.78)
    reel = Path(a.reel).resolve() if a.reel else find_example(src.name)
    case = {
        'id': a.id,
        'title': a.title or f'{(edit.get("meta") or {}).get("title") or src.name}, first {end - start:.0f} s',
        'source': str(meta['source']).replace(str(Path.home()), '~'), 'sha256': sha256(meta['source']),
        'start': start, 'end': end,
        'preset': plan.get('preset') or THEME_STYLE.get(plan.get('theme'), 'tech-talking-head'),
        'prompt': 'Edit {input} - project work/{project}, final name {name}. This is an eval run: never git commit '
                  'or push. I reply to each storyboard in my next message.',
        'replies': [a.change, 'yes'],
        'nudge': 'Use your best judgement and carry on.',
        'change_check': [{'path': 'captions.size', 'op': 'lt'}, {'path': 'progressBar', 'op': 'eq', 'value': False}],
        'caption_words': [2, 4],
        'zones': {'top_y_min': 0.06, 'card_y_max': round(max(centred, default=0.3) + 0.07, 2),
                  'side_y_max': round(cap_y - 0.14, 2), 'captions_y': [round(cap_y - 0.06, 2), round(cap_y + 0.06, 2)]},
        'contaminants': [f'work/{src.name}/', 'evals/cases/'] + ([f'examples/{reel.stem}'] if reel else []),
        'golden': {'project': f'work/{src.name}', 'reel': str(reel.relative_to(ROOT)) if reel else None,
                   'captions': [[round(c['s'] - start, 2), round(c['e'] - start, 2), ' '.join(w['w'] for w in c['words'])]
                                for c in chunks],
                   'must_say': list(dict.fromkeys(m.lower() for m in must)),
                   'cues': [{'t': round(o['s'] - start, 2), 'label': label(o)} for o in overlays if o['type'] != 'endcard'],
                   'overlays': [{'type': o['type'], 's': round(o['s'] - start, 2), 'e': round(min(o['e'], end) - start, 2),
                                 'label': label(o), 'x': o.get('x'), 'y': o.get('y')} for o in overlays]},
    }
    d = CASES / a.id
    d.mkdir(parents=True, exist_ok=True)
    save(d / 'case.json', case)
    if reel and reel.exists():
        contact_sheet(reel, d / 'golden.jpg', start, end)
    print(f'case {a.id}: {end - start:.1f} s of {case["source"]} | {len(chunks)} golden captions, '
          f'{len(case["golden"]["cues"])} cues, {len(case["golden"]["must_say"])} must-say words -> {d.relative_to(ROOT)}/')
    if a.change != DEFAULT_CHANGE:
        print('note: edit "change_check" in case.json so it tests your --change')


def make_input(case):
    """Cut the test clip once into evals/inputs/ (never committed); every run of the case edits this exact file."""
    clip = INPUTS / f'{case["id"]}.mp4'
    if clip.exists() and sha256(clip) == case.get('clip_sha256'):
        return clip
    src = Path(case['source']).expanduser()
    if not src.exists():
        sys.exit(f'source video {case["source"]} not found - raw footage only lives on the Mac that recorded it')
    if sha256(src) != case['sha256']:
        sys.exit(f'{case["source"]} changed since the case was made (sha256 mismatch)')
    INPUTS.mkdir(parents=True, exist_ok=True)
    codec = ['-c', 'copy'] if case['start'] == 0 else ['-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', '-c:a', 'copy']
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', str(case['start']), '-i', str(src), '-t',
                    str(round(case['end'] - case['start'], 3)), *codec, str(clip)], check=True)
    digest = sha256(clip)
    if case.get('clip_sha256') and digest != case['clip_sha256']:
        print('warning: the re-cut clip differs from the one earlier runs used (ffmpeg changed?) - runs record its sha256')
    elif not case.get('clip_sha256'):
        case['clip_sha256'] = digest
        save(CASES / case['id'] / 'case.json', case)
    return clip


def new_run(case, model, effort, mode):
    """Register a run (clip, run id, fixed session id) -> (run, prompt, copilot flags)."""
    cfg, version = config(), copilot_version()
    if version and version < (1, 0, 103):
        print(f'note: Copilot CLI {".".join(map(str, version))} logs only session totals, so the run gets tokens and $ '
              'but no per-step breakdown - `copilot update` first for the full log.\n')
    clip = make_input(case)
    slug = re.sub(r'[^a-z0-9]+', '-', model.lower()).strip('-')
    taken = [p.name.rsplit('-r', 1)[1] for p in RUNS.glob(f'{case["id"]}-{slug}-r*')]
    run_id = f'{case["id"]}-{slug}-r{1 + max((int(n) for n in taken if n.isdigit()), default=0)}'
    project, sid = 'eval_' + run_id.replace('-', '_'), str(uuid.uuid4())
    prompt = case['prompt'].format(input=clip.relative_to(ROOT), project=project, name=run_id)
    flags = ['--model', model, *(['--effort', effort] if effort else []), '--session-id', sid,
             '--deny-tool=shell(git commit)', '--deny-tool=shell(git push)',
             *(['--max-ai-credits', str(cfg['max_ai_credits'])] if cfg.get('max_ai_credits') else [])]
    git = lambda *args: subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()  # noqa: E731
    run = {'run_id': run_id, 'case': case['id'], 'model': model, 'effort': effort, 'agent': 'copilot-cli',
           'mode': mode, 'session_id': sid, 'project': project, 'status': 'started', 'started_at': now(),
           'git': {'sha': git('rev-parse', '--short', 'HEAD'), 'dirty': bool(git('status', '--porcelain')),
                   'dirty_files': dirty()},
           'input': {'path': str(clip.relative_to(ROOT)), 'sha256': sha256(clip)},
           'copilot_version': '.'.join(map(str, version)) if version else None}
    (RUNS / run_id).mkdir(parents=True)
    save(RUNS / run_id / 'run.json', run)
    return run, prompt, flags


def start(a):
    case = load_case(a.case)
    run, prompt, flags = new_run(case, a.model, a.effort, 'manual')
    launch = f'cd {shlex.quote(str(ROOT))} && {shlex.join(["copilot", *flags, "--name", run["run_id"], "-i", prompt])}'
    subprocess.run(['pbcopy'], input=launch, text=True, check=False)
    print(f'run {run["run_id"]} (session {run["session_id"]})\n\n1. In a new terminal (copied to the clipboard):\n\n'
          f'   {launch}\n\n'
          f'2. After the first storyboard, reply exactly:  {case["replies"][0]}\n'
          f'3. After the next storyboard, reply exactly:   {case["replies"][1]}\n'
          f'4. Any other question, reply:  {case["nudge"]}   (counted against the model)\n'
          f'5. When it has delivered (or got stuck), /exit and run:  python3 tools/eval.py collect {run["run_id"]}')


def full_render(x):
    return (x['name'].lower() in tokens.SHELLS and 'tools/render.py' in x['cmd'] and '--approved' in x['cmd']
            and '--frames' not in x['cmd'] and '--audio-only' not in x['cmd'])


def next_reply(case, proj, events, sent):
    """The scripted reply the run's state calls for; None once it rendered or keeps getting stuck."""
    if any(full_render(x) for x in (tokens.copilot_events(events)[2] if events.exists() else [])):
        return None
    change, yes = case['replies']
    when = {text: t for text, t in sent}
    boards = [p.stat().st_mtime for p in proj.glob('rounds/*/storyboard.jpg')]
    if not boards:
        reply = case['nudge']
    elif change not in when:
        reply = change
    elif not any(b > when[change] for b in boards):
        reply = case['nudge']
    else:
        reply = yes if yes not in when else case['nudge']
    return None if [text for text, _ in sent[-2:]] == [reply, reply] else reply


def drive(case, model, effort=None):
    """One unattended run: each scripted reply goes to the same session as a new prompt, then the run is collected."""
    cfg = config()
    run, prompt, flags = new_run(case, model, effort, 'unattended')
    rid, d = run['run_id'], RUNS / run['run_id']
    events, proj = SESSIONS / run['session_id'] / 'events.jsonl', ROOT / 'work' / run['project']
    # .venv/bin/python links outside the repo and Copilot's path check follows links
    venv = [f'--add-dir={Path(os.path.realpath(VENV_PY)).parents[2]}'] if VENV_PY.exists() else []
    cmd = ['copilot', *flags, *UNATTENDED, *venv, '-s']
    sent, reply, status = [], prompt, None
    with (d / 'cli.log').open('a') as out:
        for turn in range(1, cfg.get('max_turns', 6) + 1):
            print(f'{rid} turn {turn}: {reply[:90]}', flush=True)
            sent.append((reply, datetime.now().timestamp()))
            try:  # --name only names a new session
                done = subprocess.run([*cmd, *(['--name', rid] if turn == 1 else []), '-p', reply], cwd=ROOT,
                                      stdout=out, stderr=subprocess.STDOUT, timeout=60 * cfg.get('turn_minutes', 45))
            except subprocess.TimeoutExpired:
                status = 'aborted'
                print(f'{rid}: turn {turn} hit the {cfg.get("turn_minutes", 45)} min limit')
                break
            if done.returncode:
                print(f'{rid}: copilot exited with code {done.returncode} - see {(d / "cli.log").relative_to(ROOT)}')
            if not events.exists():  # model not available, not signed in, ...: no result to keep
                print((d / 'cli.log').read_text()[-600:].strip())
                shutil.rmtree(d)
                raise RuntimeError(f'Copilot never started a session for {model}')
            reply = next_reply(case, proj, events, sent)
            if reply is None:
                break
        else:
            status = 'aborted'
    collect(argparse.Namespace(run=rid, status=status, output=None))
    return rid


def run(a):
    drive(load_case(a.case), a.model, a.effort)


def batch(a):
    case = load_case(a.case)
    models = [m['id'] for m in prices.copilot_models()] if a.models == ['all'] else a.models
    if not models:
        sys.exit('no models - is the Copilot CLI installed and signed in? (`python3 tools/eval.py models`)')
    hist, secs = tokens.history(), case['end'] - case['start'] + 3
    guess = [tokens.forecast(m, secs, hist)[1] for m in models] if hist else []
    cost = sum(statistics.median(u) for u in guess if u)
    print(f'{len(models)} model(s) on {case["id"]}, one at a time: {" ".join(models)}'
          + (f'\nrough cost from earlier edits: ${cost:.2f} in total' if cost else ''), flush=True)
    failed = []
    for m in models:
        try:
            drive(case, m, a.effort)
        except (Exception, SystemExit) as e:  # one broken run must not stop the batch
            failed.append(m)
            print(f'{m}: run failed ({e}) - moving on', flush=True)
    if a.no_judge:
        report(None)
    else:  # judges every run not judged yet, then rebuilds the report
        judge(argparse.Namespace(run=None, all=True, model=None, force=False))
    if failed:
        print('no result for:', ' '.join(failed))


def models(a):
    ms = prices.copilot_models(a.refresh)
    if a.ids:
        print(' '.join(m['id'] for m in ms))
        return
    print(f'{"model":<22}{"kind":<13}{"in":>7}{"cached":>8}{"write":>7}{"out":>7}{"prompt max":>12}  ($ per 1M tokens)')
    for m in ms:
        r = prices.rates({'prices': prices.from_copilot(m['billing']['token_prices'])})
        limit = ((m.get('capabilities') or {}).get('limits') or {}).get('max_prompt_tokens')
        print(f'{m["id"]:<22}{m.get("model_picker_category") or "-":<13}'
              + ''.join(f'{"-" if r.get(f) is None else f"{r[f]:g}":>{w}}' for f, w in zip(prices.FIELDS, (7, 8, 7, 7)))
              + f'{tokens.human(limit) if limit else "-":>12}')
    print(f'{len(ms)} models. Run them all: make eval-all MODELS=all (or pick: make eval-all MODELS="a b c")')


def session_info(path):
    info = {'client': None, 'version': None, 'model': None, 'effort': None, 'first': None, 'last': None,
            'compactions': 0, 'context': 0}
    ws = path.parent / 'workspace.yaml'
    m = re.search(r'^client_name:\s*(\S+)', ws.read_text(), re.M) if ws.exists() else None
    info['client'] = m.group(1) if m else None
    for line in path.open(errors='ignore'):
        m = re.search(r'"timestamp":"([^"]+)"', line)
        if m:
            info['first'], info['last'] = info['first'] or m.group(1), m.group(1)
        if not any(f'"{k}"' in line for k in ('session.start', 'session.model_change', 'session.compaction_complete',
                                                 'session.shutdown')):
            continue
        e = json.loads(line)
        typ, d = e.get('type'), e.get('data') or {}
        if typ == 'session.start':
            info.update(version=d.get('copilotVersion'), model=d.get('selectedModel'), effort=d.get('reasoningEffort'))
        elif typ == 'session.model_change':
            info.update(model=d.get('newModel') or info['model'], effort=d.get('reasoningEffort') or info['effort'])
        elif typ == 'session.compaction_complete':
            info['compactions'] += 1
            info['context'] = max(info['context'], d.get('preCompactionTokens') or 0)
        elif typ == 'session.shutdown':
            info['context'] = max(info['context'], d.get('currentTokens') or 0)
    return info


def note(typ, d):
    if typ == 'session.compaction_complete':
        return (f'context compacted: {tokens.human(d.get("preCompactionTokens"))} -> '
                f'{tokens.human(d.get("postCompactionTokens"))} tokens')
    if typ == 'abort':
        return f'aborted ({d.get("reason")})'
    if typ == 'session.error':
        return f'error: {d.get("message") or d.get("errorType") or json.dumps(d)[:300]}'
    if typ == 'session.model_change':
        return f'model {d.get("newModel")}, effort {d.get("reasoningEffort")}'
    return f'{typ}: {d.get("agentDisplayName") or d.get("agentName") or ""}'


def timeline(path, prompts, calls, tools):
    """Every user/assistant message, model call, tool call and notable event of the session, in order, redacted."""
    items = [{'t': t, 'kind': 'user', 'text': redact(text, 4000)} for t, text in prompts]
    items += [{'t': c['t'], 'kind': 'call', 'model': c['model'], 'in': c['input'], 'cached': c['cached'],
               'written': c['written'], 'out': c['output'], 'reasoning': c['reasoning'], 'ms': c['ms'], 'usd': c['usd'],
               'src': c['src'], 'n': c['n'], 'aggregate': bool(c.get('aggregate'))} for c in calls]
    items += [{'t': x['t'], 'kind': 'tool', 'name': x['name'], 'detail': redact(x['cmd'], 600),
               'args': redact(json.dumps(x['args'], ensure_ascii=False), 800), 'ok': x['ok'],
               'ms': int((x['end'] - x['t']).total_seconds() * 1000) if x['end'] else None,
               'error': redact(x['error'], 600) if x['error'] else None, 'result': redact(x['result'], 2000)}
              for x in tools]
    for line in path.open(errors='ignore'):
        if '"assistant.message"' not in line and not any(f'"{n}"' in line for n in NOTES):
            continue
        e = json.loads(line)
        typ, d = e.get('type'), e.get('data') or {}
        if typ == 'assistant.message' and (d.get('content') or '').strip():
            items.append({'t': tokens.ts(e['timestamp']), 'kind': 'assistant', 'model': d.get('model'),
                          'text': redact(d['content'], 4000)})
        elif typ in NOTES:
            items.append({'t': tokens.ts(e['timestamp']), 'kind': 'note', 'text': redact(note(typ, d), 600)})
    items.sort(key=lambda x: x['t'])
    tokens.phases(prompts, tools, items)
    for x in items:
        x['dt'] = round((x['t'] - items[0]['t']).total_seconds(), 1)
    for x in items:
        x['t'] = x['t'].isoformat()
    return items


def rendered_name(tools):
    for x in reversed(tools):
        m = re.search(r'--name[=\s]+["\']?([\w.-]+)', x['cmd']) if full_render(x) else None
        if m:
            return m.group(1)
    return None


def probe_media(path):
    p = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
                                  capture_output=True, text=True, check=True).stdout)
    v = next((s for s in p['streams'] if s['codec_type'] == 'video'), {})
    au = next((s for s in p['streams'] if s['codec_type'] == 'audio'), {})
    num, _, den = (v.get('r_frame_rate') or '0/1').partition('/')
    err = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', str(path), '-af', 'ebur128=peak=true', '-f', 'null',
                          '-'], capture_output=True, text=True).stderr
    lufs, peak = re.findall(r'I:\s+(-?[\d.]+) LUFS', err), re.findall(r'Peak:\s+(-?[\d.]+|-inf) dBFS', err)
    return {'width': v.get('width'), 'height': v.get('height'), 'fps': round(int(num) / int(den or 1), 3),
            'vcodec': v.get('codec_name'), 'pix_fmt': v.get('pix_fmt'), 'color_space': v.get('color_space'),
            'acodec': au.get('codec_name'), 'sample_rate': int(au.get('sample_rate') or 0),
            'duration': round(float(p['format']['duration']), 3), 'lufs': float(lufs[-1]) if lufs else None,
            'true_peak': float(peak[-1]) if peak and peak[-1] != '-inf' else None}


def dirty():
    """{path: sha256} of repo files that differ from HEAD or are new, outside the eval's own folders."""
    out = subprocess.run(['git', 'ls-files', '-m', '-o', '--exclude-standard'], cwd=ROOT, capture_output=True,
                         text=True).stdout
    return {p: sha256(ROOT / p) for p in out.splitlines()
            if not p.startswith(('evals/', 'work/eval_', 'output/')) and (ROOT / p).is_file()}


def changed_outside(before):
    after = dirty()
    return sorted(p for p in {*before, *after} if before.get(p) != after.get(p))


def collect(a):
    run = load_run(a.run)
    rid, d, case = run['run_id'], RUNS / run['run_id'], load_case(run['case'])
    events = SESSIONS / run['session_id'] / 'events.jsonl'
    if not events.exists():
        sys.exit(f'no Copilot session {run["session_id"]} - launch the run with the command `start` printed')
    prompts, calls, tools = tokens.copilot_events(events)
    tokens.phases(prompts, tools, tokens.price_missing(calls, 'copilot'))
    info, items = session_info(events), timeline(events, prompts, calls, tools)
    (d / 'log.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in items))
    proj = ROOT / 'work' / run['project']
    for name in ARTIFACTS:
        if (proj / name).exists():
            shutil.copy2(proj / name, d / name)
    if (proj / 'rounds').exists():
        shutil.copytree(proj / 'rounds', d / 'rounds', dirs_exist_ok=True)
    round_times = {p.parent.name: datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat()
                   for p in proj.glob('rounds/*/storyboard.jpg')}
    name = a.output or rendered_name(tools) or rid
    master, media = ROOT / 'output' / f'{name}.mp4', None
    if master.exists():
        media = {**probe_media(master), 'nomusic': (ROOT / 'output' / f'{name}_nomusic.mp4').exists()}
        save(d / 'media.json', media)
        compact(master, d / 'reel.mp4', crf=26, width=540)  # a light preview: the master stays in output/
        contact_sheet(master, d / 'final_sheet.jpg', every=2.0)
    tot = tokens.totals(calls)
    if not tot['peak'] and info['context']:
        tot.update(peak=info['context'], peak_estimated=True)
    warnings = ['the session logged no model calls'] if not calls else []
    if calls and all(c.get('aggregate') for c in calls):
        warnings.append('this Copilot CLI logs only session totals: no per-call or per-step detail (`copilot update`)')
    if info['model'] and info['model'] != run['model']:
        warnings.append(f'the session ran {info["model"]}, not the requested {run["model"]}')
    stray = changed_outside(run['git']['dirty_files']) if 'dirty_files' in run['git'] else []
    if stray:
        warnings.append('files changed outside the eval project: ' + ', '.join(stray[:8]) + (' ...' if len(stray) > 8 else ''))
    edit = load(d / 'edit.json') if (d / 'edit.json').exists() else {}
    run.update(status=a.status or ('complete' if media else 'no-render'), collected_at=now(), client=info['client'],
               copilot_version=info['version'] or run.get('copilot_version'), effort=run.get('effort') or info['effort'],
               models_used=sorted({c['model'] for c in calls}), first_event=info['first'], last_event=info['last'],
               wall_s=round((tokens.ts(info['last']) - tokens.ts(info['first'])).total_seconds()) if info['first'] else None,
               seconds=edit.get('duration') or round(case['end'] - case['start'], 1), totals=tot,
               phases=tokens.breakdown(calls, 'phase'), by_model=tokens.breakdown(calls, 'model'),
               user_messages=sum(x['kind'] == 'user' for x in items), compactions=info['compactions'],
               round_times=round_times, output=name if media else None, warnings=warnings,
               prices=prices.info() if prices.info() != 'none' else 'Copilot billing in the session log (no list prices needed)')
    save(d / 'run.json', run)
    eval_score.show(eval_score.score_run(d, config()['groups']), rid)
    for w in warnings:
        print('warning:', w)
    print(f'{rid}: {run["status"]}, {tot["calls"]} calls, {tokens.human(tot["input"] + tot["output"])} tokens, '
          f'{tokens.dollars(tot["usd"])}')
    report(None)
    if run.get('mode') != 'unattended':
        print(f'next: make judge  ·  make rate  ·  git add -A evals && git commit -m "eval: {rid}" && git push')


def score(a):
    weights = config()['groups']
    if a.project:
        if not a.case:
            sys.exit('--project needs --case')
        eval_score.show(eval_score.score_files(Path(a.project).resolve(), load_case(a.case), weights), a.project)
        return
    if not (a.run or a.all):
        sys.exit('give a run id, --all, or --project work/<p> --case <case>')
    for rid in [r['run_id'] for r in all_runs() if r['status'] != 'started'] if a.all else [a.run]:
        eval_score.show(eval_score.score_run(RUNS / rid, weights), rid)
    report(None)


def caption_timeline(d):
    chunks = (load(d / 'edit.json').get('captions') or {}).get('chunks', []) if (d / 'edit.json').exists() else []
    return '\n'.join(f'{c["s"]:5.1f} | {" ".join(w["w"] for w in c["words"])}' for c in chunks[:150]) or '(no captions)'


def reply_json(stdout):
    """Last assistant message of a `copilot -p --output-format json` run, parsed as the judge's JSON verdict."""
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


def judge(a):
    cfg = config()
    model, template = a.model or cfg['judge_model'], Template((EVALS / 'judge_prompt.md').read_text())
    if not (a.run or a.all):
        sys.exit('give a run id or --all')
    for rid in [r['run_id'] for r in all_runs()] if a.all else [a.run]:
        d, run = RUNS / rid, load_run(rid)
        if a.all and (d / 'judge.json').exists() and not a.force:
            continue
        case, golden = load_case(run['case']), CASES / run['case'] / 'golden.jpg'
        if not (d / 'final_sheet.jpg').exists() or not golden.exists():
            print(f'{rid}: nothing to judge (no final render or no golden sheet)')
            continue
        sid = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as td:  # outside the repo: no AGENTS.md, no model names in sight
            img = Path(td) / 'sheets.jpg'
            subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(golden), '-i',
                            str(d / 'final_sheet.jpg'), '-filter_complex',
                            '[0]scale=1600:-2[a];[1]scale=1600:-2[b];[a][b]vstack=inputs=2', '-q:v', '3', str(img)],
                           check=True)
            prompt = template.safe_substitute(seconds=f'{case["end"] - case["start"]:.0f}', captions=caption_timeline(d))
            try:
                r = subprocess.run(['copilot', '-p', prompt, '--attachment', str(img), '--model', model,
                                    '--no-custom-instructions', '--no-ask-user', '--available-tools=view',
                                    '--allow-all-tools', '--session-id', sid, '--output-format', 'json'],
                                   cwd=td, capture_output=True, text=True, timeout=900)
            except subprocess.TimeoutExpired:
                print(f'{rid}: the judge took over 15 min - skipped')
                continue
        verdict, text = reply_json(r.stdout)
        crit = {k: v for k, v in ((verdict or {}).get('criteria') or {}).items()
                if isinstance(v, dict) and isinstance(v.get('score'), (int, float))}
        if not crit:
            print(f'{rid}: the judge gave no usable verdict: {(text or r.stderr or "no output")[:300]}')
            continue
        events = SESSIONS / sid / 'events.jsonl'
        usd = tokens.totals(tokens.price_missing(tokens.copilot_events(events)[1], 'copilot'))['usd'] \
            if events.exists() else None
        out = {'model': model, 'session_id': sid, 'judged_at': now(), 'criteria': crit,
               'score': round(10 * statistics.mean(v['score'] for v in crit.values()), 1), 'summary': verdict.get('summary'),
               'usd': usd, 'self_judged': model == run['model'],
               'prompt_sha': hashlib.sha256(template.template.encode()).hexdigest()[:12]}
        save(d / 'judge.json', out)
        print(f'{rid}: {model} judged {out["score"]}/100 ({tokens.dollars(usd)})')
    report(None)


def rate(a):
    rater = a.rater or subprocess.run(['git', 'config', 'user.name'], cwd=ROOT, capture_output=True,
                                      text=True).stdout.strip() or getpass.getuser()
    done = set()
    if RATINGS.exists():
        with RATINGS.open() as f:
            done = {(r['run_id'], r['rater']) for r in csv.DictReader(f)}
    todo = [r for r in all_runs() if r['case'] == a.case and (RUNS / r['run_id'] / 'reel.mp4').exists()
            and (r['run_id'], rater) not in done]
    if not todo:
        sys.exit(f'no unrated reels of {a.case} for {rater}')
    random.shuffle(todo)
    new = not RATINGS.exists()
    print(f'{len(todo)} reel(s) of {a.case} in random order, names hidden. Score each 1 (bad) to 5 (would post it); '
          'enter skips.')
    with tempfile.TemporaryDirectory() as td, RATINGS.open('a', newline='') as f:
        w = csv.DictWriter(f, ['run_id', 'rater', 'score', 'note', 'rated_at'])
        if new:
            w.writeheader()
        for i, r in enumerate(todo):
            clip = Path(td) / f'{chr(65 + i % 26)}{i // 26 or ""}.mp4'
            shutil.copy(RUNS / r['run_id'] / 'reel.mp4', clip)
            subprocess.run(['open', str(clip)], check=False)
            s = input(f'reel {clip.stem}: score 1-5: ').strip()
            if s not in {'1', '2', '3', '4', '5'}:
                print('skipped')
                continue
            w.writerow({'run_id': r['run_id'], 'rater': rater, 'score': s, 'note': input('note (optional): ').strip(),
                        'rated_at': now()})
            f.flush()
    report(None)


def report(_):
    models, best, value = eval_report.write(config(), prices.info())
    print(f'report: evals/README.md, evals/report.html ({len(models)} model(s))'
          + (f' | best quality {best["model"]}' if best else '') + (f' | best value {value["model"]}' if value else ''))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    nc = sub.add_parser('new-case', help='make a test case from an approved project')
    nc.add_argument('id')
    nc.add_argument('--from', dest='source', required=True, help='approved project, e.g. work/edits_1')
    nc.add_argument('--start', type=float, default=0.0)
    nc.add_argument('--end', type=float)
    nc.add_argument('--end-word', type=int, help='end the clip where this word (words.txt index) ends')
    nc.add_argument('--change', default=DEFAULT_CHANGE, help='the scripted change request after the 1st storyboard')
    nc.add_argument('--title')
    nc.add_argument('--reel', help='the approved reel (default: its examples/ copy)')
    st = sub.add_parser('start', help='prepare a manual run: test clip, session id, the command and replies')
    st.add_argument('case')
    st.add_argument('--model', required=True)
    st.add_argument('--effort')
    rn = sub.add_parser('run', help='one unattended run: drive the session with the scripted replies, then collect')
    rn.add_argument('case')
    rn.add_argument('--model', required=True)
    rn.add_argument('--effort')
    ba = sub.add_parser('batch', help='unattended runs of several models, then judge + report')
    ba.add_argument('case')
    ba.add_argument('--models', nargs='+', required=True, help='model ids, or "all" for every model you can pick')
    ba.add_argument('--effort')
    ba.add_argument('--no-judge', action='store_true')
    mo = sub.add_parser('models', help='Copilot models you can pick, with prices and prompt limits')
    mo.add_argument('--ids', action='store_true', help='just the ids, space-separated')
    mo.add_argument('--refresh', action='store_true')
    co = sub.add_parser('collect', help='after a run: log, $, files, score, report')
    co.add_argument('run')
    co.add_argument('--status', choices=['complete', 'no-render', 'aborted'])
    co.add_argument('--output', help='name of the final render in output/ (default: the --name of its render.py call)')
    sc = sub.add_parser('score')
    sc.add_argument('run', nargs='?')
    sc.add_argument('--all', action='store_true')
    sc.add_argument('--project')
    sc.add_argument('--case')
    jd = sub.add_parser('judge')
    jd.add_argument('run', nargs='?')
    jd.add_argument('--all', action='store_true', help='every run not judged yet')
    jd.add_argument('--force', action='store_true', help='with --all: judge again')
    jd.add_argument('--model')
    ra = sub.add_parser('rate')
    ra.add_argument('case')
    ra.add_argument('--rater')
    sub.add_parser('report')
    a = ap.parse_args()
    {'new-case': new_case, 'start': start, 'run': run, 'batch': batch, 'models': models, 'collect': collect,
     'score': score, 'judge': judge, 'rate': rate, 'report': report}[a.cmd](a)


if __name__ == '__main__':
    main()
