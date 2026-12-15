"""Eval runs: the test cases, driving Copilot CLI through an edit with scripted replies, and collecting the result.

  case  evals/cases/<id>/case.json: a clip cut from an approved edit's raw footage (never committed), the prompt,
        the scripted replies (a change request, then "yes"), the zones and the golden (approved) edit
  run   one model's attempt: a fresh Copilot session (id fixed up front) editing work/eval_<run>/ (marked eval.json:
        no render hooks, every storyboard round kept); collect() keeps what the report needs in evals/runs/<run>/
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path

from .. import media, prices, tokens
from ..plan import compile_project, label
from ..render import THEME_STYLE, compact
from ..studio import EVAL_MARKER, EVALS, EXAMPLES, OUTPUT, ROOT, VENV_PYTHON, WORK, Project, ReelError, rel
from . import score

# --- files -----------------------------------------------------------------------------------------------------------

CASES, RUNS, INPUTS, RATINGS = EVALS / 'cases', EVALS / 'runs', EVALS / 'inputs', EVALS / 'ratings.csv'


def load(p):
    return json.loads(Path(p).read_text())


def save(p, data) -> None:
    Path(p).write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str) + '\n')


def now() -> str:
    return datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def config() -> dict:
    return load(EVALS / 'config.json')


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def load_case(case_id: str) -> dict:
    if not (CASES / case_id / 'case.json').exists():
        raise ReelError(f'no case {case_id!r} - see evals/cases/ or reel eval new-case')
    return load(CASES / case_id / 'case.json')


def load_run(run_id: str) -> dict:
    if not (RUNS / run_id / 'run.json').exists():
        raise ReelError(f'no run {run_id!r} in evals/runs/')
    return load(RUNS / run_id / 'run.json')


def all_runs() -> list[dict]:
    return [load(p) for p in sorted(RUNS.glob('*/run.json'))]


# --- test cases ------------------------------------------------------------------------------------------------------

DEFAULT_CHANGE = 'Change: make the captions smaller and remove the progress bar'


def contact_sheet(video, out, start: float = 0.0, end: float | None = None, every: float = 3.0) -> None:
    media.contact_sheet(video, out, every=every, start=start, end=end, cols=8, width=200)


def find_example(project: str) -> Path | None:
    idx = EXAMPLES / 'README.md'
    m = re.search(rf'\[([\w-]+)\.mp4\][^\n]*work/{re.escape(project)}/', idx.read_text()) if idx.exists() else None
    return EXAMPLES / f'{m.group(1)}.mp4' if m else None


def new_case(case_id: str, source: str, start: float = 0.0, end: float | None = None, end_word: int | None = None,
             change: str = DEFAULT_CHANGE, title: str | None = None, reel: str | None = None) -> dict:
    project = Project.at(source)
    src = project.dir
    words, meta = load(src / 'words.json'), load(src / 'meta.json')
    if meta.get('cuts'):
        raise ReelError('that project was tightened (meta.json cuts) - pick one prepared without --tighten')
    end = round(words[end_word]['e'], 3) if end_word is not None else end
    if not end:
        raise ReelError('give --end-word <index> or --end <seconds>')
    source = source_path(meta['source'])
    edit, plan = compile_project(project).edit, score.merged_plan(src / 'plan.json')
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
    defaults = score.renderer_defaults()
    centred = [o.get('y', defaults.get(o['type'], 0.25)) for o in overlays
               if o['type'] not in score.FULLSCREEN and not score.side(o)]
    cap_y = (edit.get('captions') or {}).get('y', 0.78)
    reel_path = Path(reel).resolve() if reel else find_example(src.name)
    case = {
        'id': case_id,
        'title': title or f'{(edit.get("meta") or {}).get("title") or src.name}, first {end - start:.0f} s',
        'source': str(meta['source']).replace(str(Path.home()), '~'), 'sha256': sha256(source),
        'start': start, 'end': end,
        'preset': plan.get('preset') or THEME_STYLE.get(plan.get('theme'), 'talking-head'),
        'prompt': 'Edit {input} - project work/{project}, final name {name}. This is an eval run: never git commit '
                  'or push. I reply to each storyboard in my next message.',
        'replies': [change, 'yes'],
        'nudge': 'Use your best judgement and carry on.',
        'change_check': [{'path': 'captions.size', 'op': 'lt'}, {'path': 'progressBar', 'op': 'eq', 'value': False}],
        'caption_words': [2, 4],
        'zones': {'top_y_min': 0.06, 'card_y_max': round(max(centred, default=0.3) + 0.07, 2),
                  'side_y_max': round(cap_y - 0.14, 2), 'captions_y': [round(cap_y - 0.06, 2), round(cap_y + 0.06, 2)]},
        'contaminants': [f'work/{src.name}/', 'evals/cases/'] + ([f'examples/{reel_path.stem}'] if reel_path else []),
        'golden': {'project': f'work/{src.name}', 'reel': str(reel_path.relative_to(ROOT)) if reel_path else None,
                   'captions': [[round(c['s'] - start, 2), round(c['e'] - start, 2), ' '.join(w['w'] for w in c['words'])]
                                for c in chunks],
                   'must_say': list(dict.fromkeys(m.lower() for m in must)),
                   'cues': [{'t': round(o['s'] - start, 2), 'label': label(o)} for o in overlays if o['type'] != 'endcard'],
                   'overlays': [{'type': o['type'], 's': round(o['s'] - start, 2), 'e': round(min(o['e'], end) - start, 2),
                                 'label': label(o), 'x': o.get('x'), 'y': o.get('y')} for o in overlays]},
    }
    d = CASES / case_id
    d.mkdir(parents=True, exist_ok=True)
    save(d / 'case.json', case)
    if reel_path and reel_path.exists():
        contact_sheet(reel_path, d / 'golden.jpg', start, end)
    print(f'case {case_id}: {end - start:.1f} s of {case["source"]} | {len(chunks)} golden captions, '
          f'{len(case["golden"]["cues"])} cues, {len(case["golden"]["must_say"])} must-say words -> {rel(d)}/')
    if change != DEFAULT_CHANGE:
        print('note: edit "change_check" in case.json so it tests your --change')
    return case


def source_path(source: str) -> Path:
    """A raw video recorded in meta.json / case.json: relative to the studio, under ~, or absolute."""
    p = Path(source).expanduser()
    return p if p.is_absolute() else ROOT / p


def make_input(case: dict) -> Path:
    """Cut the test clip once into evals/inputs/ (never committed); every run of the case edits this exact file."""
    clip = INPUTS / f'{case["id"]}.mp4'
    if clip.exists() and sha256(clip) == case.get('clip_sha256'):
        return clip
    src = source_path(case['source'])
    if not src.exists():
        raise ReelError(f'source video {case["source"]} not found - raw footage only lives on the machine that recorded it')
    if sha256(src) != case['sha256']:
        raise ReelError(f'{case["source"]} changed since the case was made (sha256 mismatch)')
    INPUTS.mkdir(parents=True, exist_ok=True)
    codec = ['-c', 'copy'] if case['start'] == 0 else ['-c:v', 'libx264', '-crf', '12', '-preset', 'veryfast', '-c:a', 'copy']
    media.ffmpeg('-ss', case['start'], '-i', src, '-t', round(case['end'] - case['start'], 3), *codec, clip)
    digest = sha256(clip)
    if case.get('clip_sha256') and digest != case['clip_sha256']:
        print('warning: the re-cut clip differs from the one earlier runs used (ffmpeg changed?) - runs record its sha256')
    elif not case.get('clip_sha256'):
        case['clip_sha256'] = digest
        save(CASES / case['id'] / 'case.json', case)
    return clip


# --- driving Copilot CLI ---------------------------------------------------------------------------------------------

# unattended runs approve every tool themselves, so destructive git and rm stay off and URLs stay unapproved
UNATTENDED = ['--allow-all-tools', '--no-ask-user'] + [
    f'--deny-tool=shell({c})' for c in ('git reset', 'git checkout', 'git clean', 'git stash', 'git restore',
                                        'git rebase', 'rm')]


def copilot_version():
    try:
        out = subprocess.run(['copilot', '--version'], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'(\d+)\.(\d+)\.(\d+)', out)
    return tuple(map(int, m.groups())) if m else None


def session_log(session_id: str) -> Path:
    return tokens.copilot_home() / 'session-state' / session_id / 'events.jsonl'


def copilot_flags(model, effort, session_id) -> list[str]:
    cfg = config()
    return ['--model', model, *(['--effort', effort] if effort else []), '--session-id', session_id,
            '--deny-tool=shell(git commit)', '--deny-tool=shell(git push)',
            *(['--max-ai-credits', str(cfg['max_ai_credits'])] if cfg.get('max_ai_credits') else [])]


def copilot_turn(flags, prompt, first, run_id, log, timeout_s) -> int:
    """One prompt on the run's session; the agent works until it stops."""
    # .venv/bin/python links outside the repo and Copilot's path check follows links
    venv = [f'--add-dir={Path(os.path.realpath(VENV_PYTHON)).parents[2]}'] if VENV_PYTHON.exists() else []
    done = subprocess.run(['copilot', *flags, *UNATTENDED, *venv, '-s', *(['--name', run_id] if first else []),
                           '-p', prompt], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=timeout_s)
    return done.returncode


def copilot_ask(prompt, attachment, model, session_id, cwd, timeout_s) -> str:
    """A one-off question with an image (the judge), JSON-lines output."""
    r = subprocess.run(['copilot', '-p', prompt, '--attachment', str(attachment), '--model', model,
                        '--no-custom-instructions', '--no-ask-user', '--available-tools=view', '--allow-all-tools',
                        '--session-id', session_id, '--output-format', 'json'],
                       cwd=cwd, capture_output=True, text=True, timeout=timeout_s)
    return r.stdout or r.stderr


def check_renderer() -> None:
    """Render one frame of the demo edit: a run whose storyboards cannot render only burns money."""
    import tempfile

    from ..render import render_stills

    with tempfile.TemporaryDirectory() as td:
        try:
            render_stills('demo', [1.0], Path(td), 0.1)
        except subprocess.CalledProcessError:
            raise ReelError('the renderer cannot draw a frame (headless Chrome did not start) - fix that before paying '
                            'for runs: ./reel preview demo --times 1 -o /tmp/x.jpg shows the error') from None


def new_run(case: dict, model: str, effort: str | None, mode: str):
    """Register a run (clip, run id, fixed session id, eval-marked project) -> (run, prompt, launch flags)."""
    check_renderer()
    version = copilot_version()
    if version and version < (1, 0, 103):
        print(f'note: Copilot CLI {".".join(map(str, version))} logs only session totals, so the run gets tokens and $ '
              'but no per-step breakdown - `copilot update` first for the full log.\n')
    clip = make_input(case)
    slug = re.sub(r'[^a-z0-9]+', '-', model.lower()).strip('-')
    taken = [p.name.rsplit('-r', 1)[1] for p in RUNS.glob(f'{case["id"]}-{slug}-r*')]
    run_id = f'{case["id"]}-{slug}-r{1 + max((int(n) for n in taken if n.isdigit()), default=0)}'
    project, sid = 'eval_' + run_id.replace('-', '_'), str(uuid.uuid4())
    prompt = case['prompt'].format(input=clip.relative_to(ROOT), project=project, name=run_id)
    git = lambda *args: subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()  # noqa: E731
    run = {'run_id': run_id, 'case': case['id'], 'model': model, 'effort': effort, 'agent': 'copilot-cli',
           'mode': mode, 'session_id': sid, 'project': project, 'status': 'started', 'started_at': now(),
           'git': {'sha': git('rev-parse', '--short', 'HEAD'), 'dirty': bool(git('status', '--porcelain')),
                   'dirty_files': dirty()},
           'input': {'path': str(clip.relative_to(ROOT)), 'sha256': sha256(clip)},
           'copilot_version': '.'.join(map(str, version)) if version else None}
    (RUNS / run_id).mkdir(parents=True)
    save(RUNS / run_id / 'run.json', run)
    (WORK / project).mkdir(parents=True, exist_ok=True)  # eval mode: no render hooks, every storyboard kept
    save(WORK / project / EVAL_MARKER, {'run': run_id, 'case': case['id']})
    return run, prompt, copilot_flags(model, effort, sid)


def start(case_id: str, model: str, effort: str | None = None) -> None:
    case = load_case(case_id)
    run, prompt, flags = new_run(case, model, effort, 'manual')
    launch = f'cd {shlex.quote(str(ROOT))} && {shlex.join(["copilot", *flags, "--name", run["run_id"], "-i", prompt])}'
    if shutil.which('pbcopy'):
        subprocess.run(['pbcopy'], input=launch, text=True, check=False)
    print(f'run {run["run_id"]} (session {run["session_id"]})\n\n1. In a new terminal (copied to the clipboard on macOS):\n\n'
          f'   {launch}\n\n'
          f'2. After the first storyboard, reply exactly:  {case["replies"][0]}\n'
          f'3. After the next storyboard, reply exactly:   {case["replies"][1]}\n'
          f'4. Any other question, reply:  {case["nudge"]}   (counted against the model)\n'
          f'5. When it has delivered (or got stuck), /exit and run:  reel eval collect {run["run_id"]}')


def full_render(x: dict) -> bool:
    return x['name'].lower() in tokens.SHELLS and tokens.is_full_render(x['cmd'])


def next_reply(case: dict, proj: Path, events: Path, sent: list) -> str | None:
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


def drive(case: dict, model: str, effort: str | None = None) -> str:
    """One unattended run: each scripted reply goes to the same session as a new prompt, then the run is collected."""
    cfg = config()
    run, prompt, flags = new_run(case, model, effort, 'unattended')
    rid, d = run['run_id'], RUNS / run['run_id']
    events, proj = session_log(run['session_id']), WORK / run['project']
    sent, reply, status = [], prompt, 'aborted'
    try:
        with (d / 'cli.log').open('a') as out:
            for turn in range(1, cfg.get('max_turns', 6) + 1):
                print(f'{rid} turn {turn}: {reply[:90]}', flush=True)
                sent.append((reply, datetime.now().timestamp()))
                try:
                    code = copilot_turn(flags, reply, turn == 1, rid, out, 60 * cfg.get('turn_minutes', 45))
                except subprocess.TimeoutExpired:
                    print(f'{rid}: turn {turn} hit the {cfg.get("turn_minutes", 45)} min limit')
                    break
                if code:
                    print(f'{rid}: copilot exited with code {code} - see {rel(d / "cli.log")}')
                if not events.exists():  # model not available, not signed in, ...: no result to keep
                    print((d / 'cli.log').read_text()[-600:].strip())
                    raise RuntimeError(f'Copilot never started a session for {model}')
                reply = next_reply(case, proj, events, sent)
                if reply is None:  # it rendered (or keeps getting stuck): collect tells complete from no-render
                    status = None
                    break
    finally:  # interrupted or failed runs keep what they did; runs that never started leave nothing behind
        if events.exists():
            collect(rid, status=status)
        else:
            shutil.rmtree(d, ignore_errors=True)
    return rid


def batch(case_id: str, models: list[str], effort: str | None = None, no_judge: bool = False) -> None:
    from .judge import judge
    from .report import publish

    case = load_case(case_id)
    models = [m['id'] for m in prices.copilot_models()] if models == ['all'] else models
    if not models:
        raise ReelError('no models - is the Copilot CLI installed and signed in? (`reel eval models`)')
    hist, secs = tokens.history(), case['end'] - case['start'] + 3
    guess = [tokens.forecast(m, secs, hist)[1] for m in models] if hist else []
    cost = sum(statistics.median(u) for u in guess if u)
    print(f'{len(models)} model(s) on {case["id"]}, one at a time: {" ".join(models)}'
          + (f'\nrough cost from earlier edits: ${cost:.2f} in total' if cost else ''), flush=True)
    failed = []
    for m in models:
        try:
            drive(case, m, effort)
        except (Exception, SystemExit) as e:  # one broken run must not stop the batch
            failed.append(m)
            print(f'{m}: run failed ({e}) - moving on', flush=True)
    if no_judge:
        publish()
    else:  # judges every run not judged yet, then rebuilds the report
        judge(None, every=True)
    if failed:
        print('no result for:', ' '.join(failed))


def list_models(ids: bool = False, refresh: bool = False) -> None:
    ms = prices.copilot_models(refresh)
    if ids:
        print(' '.join(m['id'] for m in ms))
        return
    print(f'{"model":<22}{"kind":<13}{"in":>7}{"cached":>8}{"write":>7}{"out":>7}{"prompt max":>12}  ($ per 1M tokens)')
    for m in ms:
        r = prices.rates({'prices': prices.from_copilot(m['billing']['token_prices'])})
        limit = ((m.get('capabilities') or {}).get('limits') or {}).get('max_prompt_tokens')
        print(f'{m["id"]:<22}{m.get("model_picker_category") or "-":<13}'
              + ''.join(f'{"-" if r.get(f) is None else f"{r[f]:g}":>{w}}' for f, w in zip(prices.FIELDS, (7, 8, 7, 7)))
              + f'{tokens.human(limit) if limit else "-":>12}')
    print(f'{len(ms)} models. Run them all: reel eval batch <case> --models all (or pick: --models a b c)')


# --- collecting a run ------------------------------------------------------------------------------------------------

ARTIFACTS = ('plan.json', 'captions.txt', 'words.json', 'words.txt', 'meta.json', 'edit.json', 'sheet.jpg')
NOTES = ('session.compaction_complete', 'abort', 'session.error', 'session.model_change', 'subagent.started',
         'subagent.completed')
SECRETS = re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|'
                     r'xox[abprs]-[\w-]{10,}|AIza[\w-]{30,}|(?i:bearer)\s+[\w.~+/-]{16,}=*')
SECRET_KV = re.compile(r'(?i)\b(api[_-]?key|token|secret|password|passwd)(["\']?\s*[:=]\s*["\']?)([^\s"\',]{6,})')
BLOB = re.compile(r'[A-Za-z0-9+/]{400,}={0,2}')


def redact(text, limit=None) -> str:
    """Log text safe to commit: home -> ~, keys and tokens masked, base64 blobs dropped, long text cut."""
    text = str(text or '').replace(str(Path.home()), '~')
    text = BLOB.sub('[binary data]', SECRET_KV.sub(lambda m: m.group(1) + m.group(2) + '[redacted]',
                                                    SECRETS.sub('[redacted]', text)))
    return text if limit is None or len(text) <= limit else text[:limit] + f' ... [+{len(text) - limit} chars]'


def session_info(path: Path) -> dict:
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


def note(typ: str, d: dict) -> str:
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


def timeline(path: Path, prompts, calls, tools) -> list[dict]:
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


def rendered_name(tools) -> str | None:
    for x in reversed(tools):
        m = re.search(r'--name[=\s]+["\']?([\w.-]+)', x['cmd']) if full_render(x) else None
        if m:
            return m.group(1)
    return None


def probe_media(path: Path) -> dict:
    p = media.probe(path)
    v = next((s for s in p['streams'] if s['codec_type'] == 'video'), {})
    au = next((s for s in p['streams'] if s['codec_type'] == 'audio'), {})
    num, _, den = (v.get('r_frame_rate') or '0/1').partition('/')
    lufs, peak = media.ebur128(path)
    return {'width': v.get('width'), 'height': v.get('height'), 'fps': round(int(num) / int(den or 1), 3),
            'vcodec': v.get('codec_name'), 'pix_fmt': v.get('pix_fmt'), 'color_space': v.get('color_space'),
            'acodec': au.get('codec_name'), 'sample_rate': int(au.get('sample_rate') or 0),
            'duration': round(float(p['format']['duration']), 3), 'lufs': lufs, 'true_peak': peak}


def dirty() -> dict:
    """{path: sha256} of repo files that differ from HEAD or are new, outside the eval's own folders."""
    out = subprocess.run(['git', 'ls-files', '-m', '-o', '--exclude-standard'], cwd=ROOT, capture_output=True,
                         text=True).stdout
    return {p: sha256(ROOT / p) for p in out.splitlines()
            if not p.startswith(('evals/', 'work/eval_', 'output/')) and (ROOT / p).is_file()}


def changed_outside(before: dict) -> list[str]:
    after = dirty()
    return sorted(p for p in {*before, *after} if before.get(p) != after.get(p))


def collect(run_id: str, status: str | None = None, output: str | None = None) -> dict:
    from .report import publish

    run = load_run(run_id)
    rid, d, case = run['run_id'], RUNS / run['run_id'], load_case(run['case'])
    events = session_log(run['session_id'])
    if not events.exists():
        raise ReelError(f'no agent session {run["session_id"]} - launch the run with the command `start` printed')
    prompts, calls, tools = tokens.copilot_events(events)
    tokens.phases(prompts, tools, tokens.price_missing(calls, 'copilot'))
    info, items = session_info(events), timeline(events, prompts, calls, tools)
    (d / 'log.jsonl').write_text(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in items))
    proj = WORK / run['project']
    for name in ARTIFACTS:
        if (proj / name).exists():
            shutil.copy2(proj / name, d / name)
    if (proj / 'rounds').exists():
        shutil.copytree(proj / 'rounds', d / 'rounds', dirs_exist_ok=True)
    round_times = {p.parent.name: datetime.fromtimestamp(p.stat().st_mtime, UTC).isoformat()
                   for p in proj.glob('rounds/*/storyboard.jpg')}
    name = output or rendered_name(tools) or rid
    master, media_info = OUTPUT / f'{name}.mp4', None
    if master.exists():
        media_info = {**probe_media(master), 'nomusic': (OUTPUT / f'{name}_nomusic.mp4').exists()}
        save(d / 'media.json', media_info)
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
    run.update(status=status or ('complete' if media_info else 'no-render'), collected_at=now(), client=info['client'],
               copilot_version=info['version'] or run.get('copilot_version'), effort=run.get('effort') or info['effort'],
               models_used=sorted({c['model'] for c in calls}), first_event=info['first'], last_event=info['last'],
               wall_s=round((tokens.ts(info['last']) - tokens.ts(info['first'])).total_seconds())
               if info['first'] else None,
               seconds=edit.get('duration') or round(case['end'] - case['start'], 1), totals=tot,
               phases=tokens.breakdown(calls, 'phase'), by_model=tokens.breakdown(calls, 'model'),
               user_messages=sum(x['kind'] == 'user' for x in items), compactions=info['compactions'],
               round_times=round_times, output=name if media_info else None, warnings=warnings,
               prices=prices.info() if prices.info() != 'none' else 'Copilot billing in the session log (no list prices needed)')
    save(d / 'run.json', run)
    score.show(score.score_run(d, config()['groups']), rid)
    for w in warnings:
        print('warning:', w)
    print(f'{rid}: {run["status"]}, {tot["calls"]} calls, {tokens.human(tot["input"] + tot["output"])} tokens, '
          f'{tokens.dollars(tot["usd"])}')
    publish()
    if run.get('mode') != 'unattended':
        print(f'next: reel eval judge --all  ·  reel eval rate <case>  ·  git add -A evals && git commit -m "eval: {rid}"')
    return run
