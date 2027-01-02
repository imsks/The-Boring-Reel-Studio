"""The agent runner: any agent CLI (default GitHub Copilot CLI) in the background, one job at a time.

A job renders the command template from Settings (`{prompt}`, `{root}` placeholders), runs it in the studio folder,
streams its output into the job log and ends as a **draft**. Nothing is applied until the user approves the draft
(protocol: draft -> approval -> apply). Tests inject a fake runner; the real CLI is never called there.
"""
from __future__ import annotations

import inspect
import json
import queue
import re
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

from ..studio import ROOT, ReelError
from .db import DB

OnOutput = Callable[[str, str], None]  # (text, stream "out" | "err")
Runner = Callable[[list, Path, OnOutput, float], int]

PROTOCOL = (
    'Follow the working protocol in agents/PROTOCOL.md and the repo rules in AGENTS.md (skip any file that does not '
    'exist yet). This run is the DRAFT step: do NOT create, edit or delete files, do NOT render, upload, publish or send '
    'anything. The user reviews your draft in The Boring Content Studio dashboard and approves it before anything is applied. '
    'If an input is missing or ambiguous, put one batched question in a "questions" field instead of guessing. Never '
    'invent facts, numbers or quotes; mark anything unverified as such.')


def build_command(template: list[str], prompt: str, root: Path = ROOT, **extra) -> list[str]:
    """Fill {prompt}, {root} and any extra placeholder (e.g. {project}) in a command template."""
    if not template or not any('{prompt}' in c for c in template):
        raise ReelError('the agent command needs a "{prompt}" placeholder (Settings -> Agent)')
    values = {'root': str(root), **{k: str(v) for k, v in extra.items()}}
    out = []
    for c in template:
        c = c.replace('{prompt}', '\0')  # the prompt may itself contain "{root}": fill it last
        for k, v in values.items():
            c = c.replace('{' + k + '}', v)
        out.append(c.replace('\0', prompt))
    return out


def subprocess_runner(cmd: list[str], cwd: Path, on_output: OnOutput, timeout: float,
                      stop: threading.Event | None = None) -> int:
    proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, bufsize=1)
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    if stop is not None:  # Cancel in the UI
        threading.Thread(target=lambda: stop.wait() and proc.poll() is None and proc.kill(), daemon=True).start()

    def pump(stream, name):
        for line in stream:
            on_output(line, name)

    err = threading.Thread(target=pump, args=(proc.stderr, 'err'), daemon=True)
    err.start()
    try:
        pump(proc.stdout, 'out')
        rc = proc.wait()
        err.join(timeout=5)
    finally:
        timer.cancel()
        if stop is not None and not stop.is_set():
            stop.set()  # lets the watcher thread end
    return rc


def extract_json(text: str) -> dict | None:
    """The last ```json block of an agent reply (or the reply itself when it is bare JSON)."""
    blocks = re.findall(r'```(?:json)?\s*\n(.*?)```', text or '', flags=re.S)
    candidates = list(reversed(blocks)) + [text or '']
    s = (text or '')
    if '{' in s:
        candidates.append(s[s.index('{'): s.rindex('}') + 1])
    for c in candidates:
        try:
            v = json.loads(c.strip())
        except ValueError:
            continue
        if isinstance(v, dict):
            return v
    return None


class AgentRunner:
    def __init__(self, db: DB, runner: Runner = subprocess_runner, root: Path = ROOT):
        self.db, self.runner, self.root = db, runner, root
        # kind -> fn(job): drafts of these kinds are used right away (reply drafts, ideas, the weekly review);
        # they change nothing outside the dashboard, and anything they might post is gated again in the handler
        self.handlers: dict[str, Callable[[dict], None]] = {}
        self.prepare: dict[int, Callable[[Callable[[str], None]], str]] = {}  # job -> fn(log) -> prompt (e.g. fetch a transcript)
        self.stops: dict[int, threading.Event] = {}
        self._stop_aware = 'stop' in inspect.signature(runner).parameters
        self.q: queue.Queue[int] = queue.Queue()
        self._worker: threading.Thread | None = None
        self._lock = threading.Lock()

    def submit(self, kind: str, prompt: str, *, item_id=None, target_id=None, start: bool = True,
               prepare: Callable[[Callable[[str], None]], str] | None = None) -> int:
        """Queue an agent run. `prepare(log)` (optional) runs first in the worker and returns the prompt."""
        template = self.db.settings()['agent_command']
        build_command(template, 'x', self.root)  # fail early on a broken template
        job = self.db.add_job(kind, prompt=prompt, command=template, item_id=item_id, target_id=target_id)
        if prepare:
            self.prepare[job] = prepare
        self.q.put(job)
        if start:
            self._ensure_worker()
        return job

    def _ensure_worker(self) -> None:
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._loop, name='agent-jobs', daemon=True)
                self._worker.start()

    def _loop(self) -> None:
        while True:
            job_id = self.q.get()
            try:
                self.run(job_id)
            finally:
                self.q.task_done()

    def wait(self) -> None:
        self.q.join()

    def cancel(self, job_id: int) -> dict:
        job = self.db.job(job_id)
        if job['status'] not in ('queued', 'running'):
            raise ReelError(f'job {job_id} is {job["status"]}')
        self.db.update_job(job_id, status='cancelled', finished_at=time.time())
        self.db.log(job_id, '\ncancelled\n')
        ev = self.stops.get(job_id)
        if ev:
            ev.set()
        return self.db.job(job_id)

    def run(self, job_id: int) -> dict:
        """Run one queued job to the end: draft (exit 0 + output), failed or cancelled."""
        job = self.db.job(job_id)
        if job['status'] == 'cancelled':
            self.prepare.pop(job_id, None)
            return job
        self.db.update_job(job_id, status='running', started_at=time.time())
        prepare = self.prepare.pop(job_id, None)
        if prepare:
            try:
                prompt = prepare(lambda text: self.db.log(job_id, text.rstrip('\n') + '\n'))
            except Exception as e:  # e.g. YouTube refused the captions: the job fails with the reason
                self.db.log(job_id, f'error: {e}\n')
                self.db.update_job(job_id, status='failed', finished_at=time.time())
                return self.db.job(job_id)
            self.db.x('UPDATE jobs SET prompt = ? WHERE id = ?', [prompt, job_id])
            job = self.db.job(job_id)
            if job['status'] == 'cancelled':
                return job
        cmd = build_command(job['command'], job['prompt'], self.root)
        self.db.log(job_id, f'$ {cmd[0]} ... ({len(job["prompt"])} char prompt)\n')
        out: list[str] = []
        buf: list[str] = []
        last = [time.time()]

        def on_output(text: str, stream: str) -> None:
            if stream == 'out':
                out.append(text)
            buf.append(text if stream == 'out' else f'[stderr] {text}')
            if time.time() - last[0] > 1 or len(buf) > 50:
                self.db.log(job_id, ''.join(buf))
                buf.clear()
                last[0] = time.time()

        timeout = float(self.db.settings().get('agent_timeout') or 1800)
        try:
            # REEL_AGENT=1: `reel render` refuses final renders inside agent runs (those wait for the user's Approve)
            stop = self.stops[job_id] = threading.Event()
            kw = {'stop': stop} if self._stop_aware else {}
            rc = self.runner(['env', 'REEL_AGENT=1', *cmd], self.root, on_output, timeout, **kw)
        except FileNotFoundError:
            rc = 127
            buf.append(f'agent CLI not found: {cmd[0]} - install it or change Settings -> Agent command\n')
        except Exception as e:  # a runner crash must not kill the worker thread
            rc = 1
            buf.append(f'runner error: {e}\n')
        self.stops.pop(job_id, None)
        if buf:
            self.db.log(job_id, ''.join(buf))
        if self.db.job(job_id)['status'] == 'cancelled':
            return self.db.job(job_id)
        text = ''.join(out).strip()
        ok = rc == 0 and bool(text)
        self.db.update_job(job_id, status='draft' if ok else 'failed', draft=text, finished_at=time.time(),
                           result=extract_json(text) or {})
        if not ok:
            self.db.log(job_id, f'\nexit {rc}' + ('' if text else ' (no output)') + '\n')
        elif job['kind'] in self.handlers:
            try:
                self.handlers[job['kind']](self.db.job(job_id))
                self.db.update_job(job_id, status='applied')
            except Exception as e:  # keep the draft; the error goes to the log
                self.db.log(job_id, f'\ncould not use the draft: {e}\n')
        return self.db.job(job_id)

    def busy(self, kind: str) -> bool:
        return bool(self.db.q("SELECT id FROM jobs WHERE kind = ? AND status IN ('queued', 'running')", [kind]))


# --- approve / reject: only approved drafts change anything -----------------------------------------------------------

def _lines(v) -> str:
    if isinstance(v, list):
        return '\n'.join(f'{c.get("t") or c.get("time") or c.get("start", "")} {c.get("title", "")}'.strip()
                         if isinstance(c, dict) else str(c) for c in v)
    return str(v or '')


def apply_package(db: DB, target_id: int, data: dict) -> dict:
    titles = []
    for t in data.get('titles') or []:
        titles.append({'text': t, 'score': None} if isinstance(t, str) else
                      {'text': str(t.get('text') or t.get('title') or ''), 'score': t.get('score'), 'why': t.get('why', '')})
    titles = [t for t in titles if t['text']]
    fields = {'titles': titles}
    title = data.get('title') or (titles[0]['text'] if titles else '')
    if title:
        fields['title'] = title
    for k in ('description', 'pinned_comment'):
        if data.get(k):
            fields[k] = str(data[k])
    if data.get('chapters'):
        fields['chapters'] = _lines(data['chapters'])
    if data.get('tags'):
        fields['tags'] = data['tags'] if isinstance(data['tags'], list) else str(data['tags'])
    return db.save_package(target_id, **fields)


def approve(db: DB, job_id: int, draft: str | None = None) -> dict:
    """Apply an agent draft (optionally edited by the user first)."""
    job = db.job(job_id)
    if job['status'] != 'draft':
        raise ReelError(f'job {job_id} is {job["status"]}; only drafts can be approved')
    text = job['draft'] if draft is None else draft
    data = extract_json(text) or {}
    if job['kind'] == 'package':
        if not data:
            raise ReelError('the draft has no JSON block to apply - edit it (```json {...} ```) or reject it')
        apply_package(db, job['target_id'], data)
    elif job['kind'] == 'research' and job['item_id']:
        it = db.item(job['item_id'])
        stamp = time.strftime('%Y-%m-%d')
        db.update_item(job['item_id'], research=f'{it["research"] or ""}\n\n## Research {stamp}\n\n{text}'.strip())
    elif job['kind'] == 'weekly_review':
        for n, action in enumerate((data.get('actions') or [])[:3]):
            title = action if isinstance(action, str) else action.get('title') or action.get('action') or json.dumps(action)
            db.add_task(f'Mentor: {title}', time.time() + 86400 * (n + 1), kind='mentor', key=f'mentor:{job_id}:{n}')
    db.update_job(job_id, status='applied', draft=text, result=data)
    return db.job(job_id)


def reject(db: DB, job_id: int) -> dict:
    job = db.job(job_id)
    if job['status'] in ('applied',):
        raise ReelError(f'job {job_id} was already applied')
    db.update_job(job_id, status='rejected')
    return db.job(job_id)


# --- prompts (the skills hold the method; these only give the inputs and the output shape) -------------------------

def _clip(s: str, n: int = 30_000) -> str:
    return s if len(s) <= n else s[:n] + '\n...(truncated)'


def package_prompt(item: dict, target: dict, package: dict, links: str = '') -> str:
    proj = item.get('project') or ''
    files = [f for f in (f'{proj}/words.txt' if proj else '', item.get('blueprint') or '', f'{proj}/captions.txt' if proj else '')
             if f and (ROOT / f).exists()]
    return '\n'.join([
        f'You are the Packager. Use skills/package/SKILL.md (and skills/viral-research/SKILL.md for title patterns). {PROTOCOL}',
        '',
        f'Video: "{item["title"]}" - platform {target["platform"]}' + (f' ({target["account"]})' if target.get('account') else ''),
        f'Idea: {item.get("idea") or "-"}',
        f'Project folder: {proj or "-"}; read these for the content: {", ".join(files) or "(none - ask)"}',
        f'Current package: {json.dumps({k: package.get(k) for k in ("title", "description", "chapters", "tags")}, ensure_ascii=False)}',
        '',
        'Rules: title <= 60 chars and delivered in the first 60 s; description opens with a hook in the first 150 chars; '
        'chapters start at 0:00, >= 3, each >= 10 s (use real timestamps from the transcript, never invent); '
        'thumbnail text <= 4 words; Shorts link back to the long-form.',
        *([links] if links else []),
        'Reply with a short rationale, then ONE ```json block: {"titles": [{"text", "score" (1-10), "why"}] x10, '
        '"title", "description", "chapters" ("0:00 Intro\\n..."), "tags": [...], "pinned_comment", '
        '"thumbnail_texts": [3 options, <= 4 words], "questions": []}',
    ])


def research_prompt(topic: str, outliers: list[dict] | None = None) -> str:
    data = ''
    if outliers:
        rows = [{k: o.get(k) for k in ('title', 'channel', 'views', 'median', 'outlier', 'url')} for o in outliers[:25]]
        rows_json = _clip(json.dumps(rows, ensure_ascii=False), 12_000)
        data = f'\nYouTube Data API outliers already fetched (views / channel median):\n{rows_json}\n'
    return '\n'.join([
        f'You are the Researcher. Use skills/viral-research/SKILL.md. {PROTOCOL}',
        f'Topic: {topic}', data,
        'Reply in markdown: outlier videos (views / channel median), title patterns, hooks, gaps nobody covers, the '
        'questions people ask in comments, then ONE ```json block: {"outliers": [...], "title_patterns": [...], '
        '"hooks": [...], "gaps": [...], "ideas": [{"title", "why"}], "questions": []}',
    ])


def weekly_prompt(summary: dict) -> str:
    return '\n'.join([
        'You are the Analyst and the Mentor. Use skills/channel-review/SKILL.md for the weekly report. ' + PROTOCOL,
        'Channel data for the last weeks (from the dashboard; retention drops come with the transcript line):',
        _clip(json.dumps(summary, ensure_ascii=False, default=str), 40_000),
        'Reply in markdown: what worked, what did not (with the numbers), a critique of the last video, the cadence vs '
        'the goal, then ONE ```json block: {"actions": [3 concrete actions for next week], "critique": "...", '
        '"cadence": {"long": n, "shorts": n}, "questions": []}',
    ])


# --- plain background jobs (uploads, syncs, thumbnail renders) share the jobs table and its log ------------------------

def run_job(db: DB, kind: str, fn: Callable[[Callable[[str], None]], object], *, item_id=None, target_id=None,
            background: bool = True) -> int:
    """fn(log) in a thread; the job ends as done (result = its return value) or failed (the error in the log)."""
    job_id = db.add_job(kind, item_id=item_id, target_id=target_id, status='running')
    db.update_job(job_id, started_at=time.time())

    def log(text: str) -> None:
        db.log(job_id, text.rstrip('\n') + '\n')

    def work() -> None:
        try:
            res = fn(log)
            db.update_job(job_id, status='done', finished_at=time.time(),
                          result=res if isinstance(res, dict) else {'value': res} if res is not None else {})
        except ReelError as e:
            log(f'error: {e}')
            db.update_job(job_id, status='failed', finished_at=time.time())
        except Exception as e:  # keep the daemon alive; the message goes to the job log
            log(f'error: {type(e).__name__}: {e}')
            db.update_job(job_id, status='failed', finished_at=time.time())

    if background:
        threading.Thread(target=work, name=f'job-{job_id}', daemon=True).start()
    else:
        work()
    return job_id


def improve_prompt(video: dict, transcript: str = '', source: str = '', links: str = '') -> str:
    """A better title, description (hook + chapters + hashtags) and tags for a video already on YouTube."""
    current = {k: video.get(k) for k in ('title', 'description', 'tags', 'views', 'ctr', 'duration')}
    have = bool(transcript.strip())
    return '\n'.join([
        f'You are the Packager. Use skills/package/SKILL.md. {PROTOCOL}',
        'Know the creator first: run `./reel profile`.',
        f'A video already on YouTube needs a better title, description and tags. Current: {json.dumps(current, ensure_ascii=False)}',
        (f'What is said in it (transcript from {source}, "[m:ss]" = time in the video):\n{_clip(transcript, 40_000)}' if have else
         'No transcript is available: work from the current title and description only; do not invent content, and '
         'leave out the chapters.'),
        'Rules: title <= 60 chars, the promise delivered in the first 60 s, no clickbait the video does not pay off. '
        'Description: a hook in the first 150 chars (the promise, not a link), 2-4 short lines on what the viewer gets, '
        + ('then chapters (one per line "0:00 Title", the first at 0:00, at least 3, each at least 10 s, times taken from '
           'the transcript only), ' if have else '')
        + 'keep the existing links/credits from the current description, then 3 relevant hashtags on the last line. '
        'Tags: 8-15, most specific first. Never invent facts or numbers.',
        'The title and description are published exactly as written: NO notes to the creator, no placeholders, no '
        '"[UNVERIFIED ...]" / "[TODO]" / "add X here", no remarks about what you kept or left out. Put every question, '
        'doubt or missing fact in "why" instead, and simply leave out what you cannot verify.',
        *([links] if links else []),
        'Reply with one line of why, then ONE ```json block: {"title", "description", "tags": [...], "why"}',
    ])


def thumb_text_prompt(title: str, transcript: str = '', blueprint: str = '') -> str:
    return '\n'.join([
        f'You write YouTube thumbnail text. Use skills/package/SKILL.md (thumbnail rules). {PROTOCOL}',
        'Know the creator first: run `./reel profile`.',
        f'Video title: {title}',
        f'Blueprint: {blueprint}' if blueprint else '',
        f'Transcript:\n{_clip(transcript, 15_000)}' if transcript else '',
        'Give 5 options of at most 4 words each: big, curiosity, complementing (not repeating) the title; mark the one word '
        'to highlight as *word*. Optionally 3 stamps (a number or score from the video, e.g. "4/10", "$500"), never invented.',
        'Reply with ONE ```json block: {"texts": ["...", ...], "stamps": ["..."]}',
    ])


def replies_prompt(comments: list[dict], channel: str = '') -> str:
    rows = [{'id': c['id'], 'video': c.get('video_title', ''), 'author': c.get('author', ''), 'comment': c.get('text', '')}
            for c in comments]
    return '\n'.join([
        f'You reply to YouTube comments for the creator of {channel or "this channel"}. {PROTOCOL}',
        'Write one short, warm, human reply per comment in the creator\'s voice and the comment\'s language (Hinglish stays '
        'Hinglish). Answer questions only with what you can verify from the video/transcript in this repo; otherwise say '
        'you will cover it. No links, no hashtags, no emojis spam, never promise anything.',
        'For each comment also say whether it is "simple": ONLY short praise or thanks with nothing to answer (no question, '
        'no criticism, no request, no link, not spam). When unsure: false.',
        _clip(json.dumps(rows, ensure_ascii=False), 30_000),
        'Reply with ONE ```json block: {"replies": [{"id", "reply", "simple": true|false}]}',
    ])


def ideas_prompt(summary: dict, outliers: list[dict] | None = None, topic: str = '') -> str:
    data = ''
    if outliers:
        rows = [{k: o.get(k) for k in ('title', 'channel', 'views', 'outlier', 'url')} for o in outliers[:25]]
        data = ('\nSimilar videos that did well (views / their channel median), from the YouTube API:\n'
                + json.dumps(rows, ensure_ascii=False))
    return '\n'.join([
        f'You are the Researcher. Use skills/viral-research/SKILL.md. {PROTOCOL}',
        f'Topic: {topic or "what this creator should make next"}. Know the creator first: run `./reel profile`.',
        '' if outliers else 'No YouTube API data here: research on the web (YouTube search/trending pages, articles, '
        'Reddit, competitors) as the skill says, and only cite videos and numbers you actually opened.',
        f'The channel so far:\n{_clip(json.dumps(summary, ensure_ascii=False, default=str), 20_000)}{data}',
        'Suggest 5 videos to make next. Each: a title (<= 60 chars), why it can work for THIS channel (one or two lines, '
        'plain words), and proof = real videos from the data above or that you opened (never invent links or numbers; '
        'empty if none). '
        'Reply with ONE ```json block: {"ideas": [{"title", "why", "format": "long|short", "proof": [{"title", "url", '
        '"views", "outlier"}]}]}',
    ])


def edit_prompt(project: str, *, account: str = '', idea: str = '', sample: str = '', reference: str = '') -> str:
    look = (f'Edit it like samples/{sample}.mp4 (AGENTS.md rule 3: use its preset, or view samples/{sample}.jpg and write '
            f'styles/{sample}.json).') if sample else (
        f'The user gave a reference link that could not be saved ({reference}); use the default look and say so.'
        if reference else 'No reference: use the profile\'s default look.')
    return '\n'.join([
        f'Edit the raw video in {project}/ into a vertical reel with The Boring Reel Studio: follow skills/edit-reel/SKILL.md '
        'and AGENTS.md ("Edit <video>" steps after `reel start`, which already ran).',
        f'Account: {account or "(not given)"}. {look}',
        f'The creator\'s idea / instructions: {idea}' if idea else 'No extra instructions.',
        f'Write {project}/captions.txt and {project}/plan.json, then run `./reel storyboard {project} --no-open` and fix '
        'its errors until it passes.',
        'You run unattended in The Boring Content Studio dashboard: do NOT ask questions and do NOT wait; if there is no studio.json '
        'use the neutral defaults with the account handle, and list your questions and assumptions at the end. '
        f'Only write inside {project}/ (and styles/ for a new look). NEVER run `reel render`, commit or push: the user '
        'reviews the storyboard (the canvas) and approves it in the dashboard. Never invent facts; flag unverified claims.',
        'End with a short note: the look, what appears when, and any flagged claims.',
    ])


def change_prompt(project: str, request: str) -> str:
    return '\n'.join([
        f'The user reviewed the storyboard of {project}/ and asks for changes:',
        request.strip(),
        f'Edit {project}/plan.json and/or {project}/captions.txt accordingly (skills/edit-reel/SKILL.md, docs/COMPONENTS.md), '
        f'then run `./reel storyboard {project} --no-open` and fix its errors until it passes.',
        f'Unattended: do not ask, do not wait. Only write inside {project}/. NEVER run `reel render`, commit or push. '
        'End with a short note of what you changed.',
    ])


def fix_prompt(project: str, errors: str) -> str:
    return (f'`./reel storyboard {project} --no-open` failed:\n{_clip(errors, 6000)}\n'
            f'Fix {project}/plan.json / captions.txt (docs/COMPONENTS.md) so it passes. Only write inside {project}/. '
            'Never render, commit or push.')
