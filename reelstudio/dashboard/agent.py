"""The agent runner: any agent CLI (default GitHub Copilot CLI) in the background, one job at a time.

A job renders the command template from Settings (`{prompt}`, `{root}` placeholders), runs it in the studio folder,
streams its output into the job log and ends as a **draft**. Nothing is applied until the user approves the draft
(protocol: draft -> approval -> apply). Tests inject a fake runner; the real CLI is never called there.
"""
from __future__ import annotations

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
    'anything. The user reviews your draft in the Growth Studio dashboard and approves it before anything is applied. '
    'If an input is missing or ambiguous, put one batched question in a "questions" field instead of guessing. Never '
    'invent facts, numbers or quotes; mark anything unverified as such.')


def build_command(template: list[str], prompt: str, root: Path = ROOT) -> list[str]:
    if not template or not any('{prompt}' in c for c in template):
        raise ReelError('the agent command needs a "{prompt}" placeholder (Settings -> Agent)')
    return [c.replace('{prompt}', prompt).replace('{root}', str(root)) for c in template]


def subprocess_runner(cmd: list[str], cwd: Path, on_output: OnOutput, timeout: float) -> int:
    proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, bufsize=1)
    timer = threading.Timer(timeout, proc.kill)
    timer.start()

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
        self.q: queue.Queue[int] = queue.Queue()
        self._worker: threading.Thread | None = None
        self._lock = threading.Lock()

    def submit(self, kind: str, prompt: str, *, item_id=None, target_id=None, start: bool = True) -> int:
        template = self.db.settings()['agent_command']
        build_command(template, 'x', self.root)  # fail early on a broken template
        job = self.db.add_job(kind, prompt=prompt, command=template, item_id=item_id, target_id=target_id)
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

    def run(self, job_id: int) -> dict:
        """Run one queued job to the end: draft (exit 0 + output) or failed."""
        job = self.db.job(job_id)
        cmd = build_command(job['command'], job['prompt'], self.root)
        self.db.update_job(job_id, status='running', started_at=time.time())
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
            rc = self.runner(cmd, self.root, on_output, timeout)
        except FileNotFoundError:
            rc = 127
            buf.append(f'agent CLI not found: {cmd[0]} - install it or change Settings -> Agent command\n')
        except Exception as e:  # a runner crash must not kill the worker thread
            rc = 1
            buf.append(f'runner error: {e}\n')
        if buf:
            self.db.log(job_id, ''.join(buf))
        text = ''.join(out).strip()
        ok = rc == 0 and bool(text)
        self.db.update_job(job_id, status='draft' if ok else 'failed', draft=text, finished_at=time.time(),
                           result=extract_json(text) or {})
        if not ok:
            self.db.log(job_id, f'\nexit {rc}' + ('' if text else ' (no output)') + '\n')
        return self.db.job(job_id)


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


def package_prompt(item: dict, target: dict, package: dict) -> str:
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
