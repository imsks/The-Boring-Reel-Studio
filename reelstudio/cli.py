"""`reel` - the command line of The Boring Reel Studio (`reel <command> --help` for any command).

Usually your AI agent runs these for you (skills/edit-reel/SKILL.md). The flow:
  reel start ~/Downloads/raw.mp4 --name my_reel        prepare + transcribe + contact sheet
  (the agent writes work/my_reel/captions.txt + plan.json)
  reel storyboard work/my_reel                         preview frames of the planned edit - wait for "yes"
  reel render work/my_reel --name my-reel --approved   the final reel in output/
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from .studio import ReelError, load_profile

# --- making a reel ------------------------------------------------------------------------------------------------------

def cmd_start(a):
    from .prepare import start

    start(a.video, a.name, load_profile(), language=a.lang, prompt=a.prompt, engine=a.engine, sheet=not a.no_sheet,
          fps=a.fps, start=a.start, end=a.end, tighten=a.tighten, keep=a.keep, crf=a.crf, size=a.size)


def cmd_transcribe(a):
    from .prepare import transcribe

    p = load_profile()
    transcribe(a.audio, a.lang or p.language, p.vocabulary if a.prompt is None else a.prompt, out_dir=a.out, chunk=a.chunk,
               engine=a.engine or p.transcriber)


def cmd_align(a):
    from .prepare import align

    p = load_profile()
    print(f'{len(align(a.wav, a.lang or p.language, p.transcriber))} words -> {Path(a.wav).parent}/words.txt')


def cmd_longform(a):
    from . import longform
    from .studio import Project

    if a.action == 'find':
        longform.find_cmd(a.target, a.phrases)
    elif a.action == 'assemble':
        longform.assemble(Project.at(a.target))
    else:
        longform.captions(Project.at(a.target))


def cmd_sheet(a):
    from .media import contact_sheet

    times = [float(x) for x in a.times.split(',') if x.strip()] if a.times else None
    n, size = contact_sheet(a.video, a.out, every=a.every, times=times, start=a.start, end=a.end, cols=a.cols, width=a.width)
    print(f'wrote {a.out} ({n} frames, {size[0]}x{size[1]})')


def cmd_storyboard(a):
    from .render import make_storyboard
    from .studio import Project

    sb = make_storyboard(Project.at(a.project), load_profile(), every=a.every, show=not a.no_open)
    print('\n'.join(sb.lines))
    if sb.issues:
        print(f'{len(sb.issues)} warning(s) - fix them in the next round or tell the user why not:')
        print('\n'.join(f'  {i}' for i in sb.issues))
    print('-> show it to the user; full render only after they say yes (reel render ... --approved)')


def cmd_preview(a):
    from .plan import compile_project
    from .render import edit_duration, even_times, render_sheet
    from .studio import Project

    edit = a.edit
    if edit != 'demo' and not edit.endswith('.json'):  # a project folder: compile it first
        project = Project.at(edit)
        compile_project(project, load_profile())
        edit = str(project / 'edit.json')
    times = [float(x) for x in a.times.split(',')] if a.times else even_times(edit_duration(edit), a.every or 2.0)
    render_sheet(edit, times, a.out, a.cols, a.scale)
    print(f'wrote {a.out} ({len(times)} frames)')


def cmd_render(a):
    import os

    from .render import render
    from .studio import Project

    if os.environ.get('REEL_AGENT') and not a.frames:
        raise ReelError('final renders are started by the user (dashboard Approve), not by an agent run; '
                        'use --frames for a test render')

    render(Project.at(a.project), a.name, approved=a.approved, frames=a.frames, audio_only=a.audio_only,
           concurrency=a.concurrency, studio=load_profile())


# --- voice, clone, face -------------------------------------------------------------------------------------------------

def cmd_voiceover(a):
    from .voice import VoiceProfile, make_voiceover, parse_script

    p = load_profile()
    profile = VoiceProfile.load(p.require(a.voice or p.voice, 'voice profile', '--voice'))
    lines = parse_script(Path(a.script).read_text()) if a.script else [(a.text or '', None)]
    make_voiceover(lines, Path(a.out), profile, language=a.lang or profile.language or p.language,
                   reference=Path(a.ref) if a.ref else None, seed=a.seed, cfg=a.cfg, best_of=a.best_of,
                   temperature=a.temperature, gap=a.gap, use_model=not a.no_rvc, align=not a.no_align, check=a.check,
                   transcriber=p.transcriber)


def cmd_voice_import(a):
    from .voice import import_voice

    p = load_profile()
    project = import_voice(a.audio, a.name, a.lang or p.language, p.vocabulary if a.prompt is None else a.prompt,
                           engine=p.transcriber)
    if a.train:
        from .clone import Clone, add_recording

        add_recording(Clone(p.require(a.voice or p.voice, 'clone name', '--voice')), project / 'voice.wav', a.name)


def cmd_voice_server(a):
    from .studio import VENDOR

    serve = VENDOR / 'zonos3' / 'servers' / 'mlx' / 'scripts' / 'serve.sh'
    if not serve.exists():
        raise ReelError('the voice engine is not installed - run: make setup (Apple Silicon)')
    print('ZONOS3 on http://127.0.0.1:1919 - stop it with Ctrl-C when done (it holds several GB of memory)', flush=True)
    return subprocess.run([str(serve), *a.args], cwd=VENDOR / 'zonos3').returncode


def cmd_clone(a):
    from . import clone as c

    p = load_profile()
    sub = a.clone_cmd
    if sub == 'init':
        c.init_clone(a.name, a.consent)
        return
    if sub == 'import':
        c.import_bundle(Path(a.bundle))
        return
    if sub == 'status':
        names = [a.name] if a.name else c.all_clones()
        print('\n'.join(c.status_report(c.Clone(n)) for n in names) or 'no clones yet - start with: reel clone init <name> --consent "..."')
        return
    clone = c.Clone(p.require(a.name or p.voice, 'clone name', 'a name'))
    if sub == 'add':
        c.add_footage(clone, a.files)
    elif sub == 'voice':
        c.build_references(clone, a.lang or p.language, a.real, engine=p.transcriber)
    elif sub == 'train':
        c.train_voice(clone, a.epochs, a.fresh)
    elif sub == 'face':
        c.build_face_library(clone)
    elif sub == 'export':
        c.export_bundle(clone, Path(a.out) if a.out else None)
        return
    print(c.status_report(clone))


def cmd_face(a):
    from .clone import face_drive, face_lipsync
    from .studio import Project

    p = load_profile()
    if a.face_cmd == 'drive':
        face_drive(Project.at(a.project), p.require(a.name or p.face, 'face clone', '--name'), a.size, a.zoom, a.eye, a.only,
                   a.exclude)
    else:
        face_lipsync(Project.at(a.project), a.version)


# --- samples, costs, setup, evals ---------------------------------------------------------------------------------------

def cmd_samples(a):
    from . import samples

    if a.samples_cmd == 'add':
        samples.add_all(a.urls, a.name, a.cookies)
    else:
        samples.rename(a.old, a.new)


def cmd_tokens(a):
    from .tokens import report

    report(a.video, a.refresh)


def cmd_estimate(a):
    from .tokens import estimate

    estimate(a.video, a.seconds, a.model)


def cmd_profile(a):
    from .studio import profile_summary

    p = load_profile()
    if a.json:
        import json

        print(json.dumps(p.data, indent=1, ensure_ascii=False))
    else:
        print(profile_summary(p))


def cmd_init(a):
    from .studio import init_profile

    init_profile(name=a.creator, handle=a.handle, language=a.language, vocabulary=a.vocabulary, captions=a.captions,
                 style=a.style, cta=a.cta, accent=a.accent, voice=a.voice, hooks=a.after_render, force=a.force)


def cmd_doctor(a):
    from .studio import doctor

    return 0 if doctor() else 1


def cmd_assets(a):
    from .assets import fetch

    fetch(force=a.force)


def cmd_docs(a):
    from .plan import update_docs

    ok = update_docs(check=a.check)
    if a.check:
        print('docs/COMPONENTS.md is current' if ok else 'docs/COMPONENTS.md is stale - run: reel docs')
    return 0 if ok else 1


def cmd_oss(a):
    from .oss import export

    export(Path(a.dest), a.url, force=a.force, allow_dirty=a.allow_dirty)


def cmd_eval(a):
    from .evals import judge, report, runs, score

    sub = a.eval_cmd
    if sub == 'new-case':
        runs.new_case(a.id, a.source, a.start, a.end, a.end_word, a.change, a.title, a.reel)
    elif sub == 'start':
        runs.start(a.case, a.model, a.effort)
    elif sub == 'run':
        runs.drive(runs.load_case(a.case), a.model, a.effort)
    elif sub == 'batch':
        runs.batch(a.case, a.models, a.effort, a.no_judge)
    elif sub == 'models':
        runs.list_models(a.ids, a.refresh)
    elif sub == 'collect':
        runs.collect(a.run, a.status, a.output)
    elif sub == 'score':
        weights = runs.config()['groups']
        if a.project:
            from .studio import Project

            if not a.case:
                raise ReelError('--project needs --case')
            score.show(score.score_files(Project.at(a.project).dir, runs.load_case(a.case), weights), a.project)
            return
        if not (a.run or a.all):
            raise ReelError('give a run id, --all, or --project work/<p> --case <case>')
        for rid in [r['run_id'] for r in runs.all_runs() if r['status'] != 'started'] if a.all else [a.run]:
            score.show(score.score_run(runs.RUNS / rid, weights), rid)
        report.publish()
    elif sub == 'judge':
        judge.judge(a.run, a.all, a.force, a.model)
    elif sub == 'rate':
        judge.rate(a.case, a.rater)
    else:
        report.publish()


# --- content studio: dashboard, items, publishing (reelstudio/dashboard/) ----------------------------------------------

def cmd_dashboard(a):
    from .dashboard import commands

    return commands.dashboard(a)


def cmd_items(a):
    from .dashboard import commands

    return commands.items(a)


def cmd_publish(a):
    from .dashboard import commands

    return commands.publish(a)


def cmd_thumbnail(a):
    from .dashboard import commands

    return commands.thumbnail(a)


# --- the parser ---------------------------------------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog='reel', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True, metavar='<command>')

    def cmd(name, fn, help_, parent=sub):
        p = parent.add_parser(name, help=help_, description=help_)
        p.set_defaults(fn=fn)
        return p

    def group(name, help_, fn=None):
        p = cmd(name, fn, help_)
        return p.add_subparsers(dest=f'{name}_cmd', required=True, metavar='<subcommand>')

    p = cmd('start', cmd_start, 'raw video -> work/<name>/: proxy video, clean voice, transcript (words.txt), contact sheet')
    p.add_argument('video')
    p.add_argument('--name', required=True, help='project folder work/<name> (short snake_case)')
    p.add_argument('--tighten', type=float, default=0.0, help='cut pauses longer than this (s); 0.45 for raw takes')
    p.add_argument('--keep', default='', help='only these source ranges, e.g. "0-37.4,52.1-55.3" (best of retakes)')
    p.add_argument('--start', type=float, default=0.0)
    p.add_argument('--end', type=float, default=0.0, help='0 = until the end')
    p.add_argument('--fps', type=int, default=30)
    p.add_argument('--crf', type=int, default=14)
    p.add_argument('--size', default='1080x1920', help='proxy WxH; 1920x1080 for long-form YouTube (plan: "width"/"height")')
    p.add_argument('--lang', help='spoken language (default: studio.json)')
    p.add_argument('--prompt', help='transcription hint: names and jargon, in the spoken script (Devanagari for Hindi)')
    p.add_argument('--engine', help='mlx-whisper | faster-whisper (default: studio.json, auto)')
    p.add_argument('--no-sheet', action='store_true')
    p = cmd('transcribe', cmd_transcribe, 're-run the transcript, e.g. with a better --prompt')
    p.add_argument('audio')
    for flag in ('--lang', '--prompt', '--engine', '--out'):
        p.add_argument(flag)
    p.add_argument('--chunk', type=float, default=12.0, help='max seconds per decoded piece')
    p = cmd('align', cmd_align, 'script-first word timings for a voiceover (needs <wav>.segments.json)')
    p.add_argument('wav')
    p.add_argument('--lang')
    p = cmd('longform', cmd_longform, '16:9 long-form: find phrases, assemble a cut (cut.json), speaker captions (skills/edit-longform)')
    p.add_argument('action', choices=['find', 'assemble', 'captions'])
    p.add_argument('target', help='work/<p> (or a words.json for find)')
    p.add_argument('phrases', nargs='*', help='find: phrases to locate')
    p = cmd('sheet', cmd_sheet, 'contact sheet (timestamped frame grid) of any video')
    p.add_argument('video')
    p.add_argument('-o', '--out', required=True)
    p.add_argument('--every', type=float, default=2.0)
    p.add_argument('--times', default='')
    p.add_argument('--start', type=float, default=0.0)
    p.add_argument('--end', type=float)
    p.add_argument('--cols', type=int, default=6)
    p.add_argument('--width', type=int, default=270)
    p = cmd('storyboard', cmd_storyboard, 'the approval gate: check the plan, frames of the planned edit -> storyboard.jpg')
    p.add_argument('project')
    p.add_argument('--every', type=float, default=3.0)
    p.add_argument('--no-open', action='store_true')
    p = cmd('preview', cmd_preview, 'stills of an edit (a project, an edit.json, or "demo" = every component) in one sheet')
    p.add_argument('edit')
    p.add_argument('-o', '--out', required=True)
    p.add_argument('--times', default='')
    p.add_argument('--every', type=float, default=0)
    p.add_argument('--cols', type=int, default=6)
    p.add_argument('--scale', type=float, default=0.3)
    p = cmd('render', cmd_render, 'the final reel (only after the user approved the storyboard), a partial test or a re-mix')
    p.add_argument('project')
    p.add_argument('--name', help='output/<name>.mp4 (kebab-case)')
    p.add_argument('--approved', action='store_true', help='the user said yes to the current storyboard')
    p.add_argument('--frames', help='partial test render, e.g. 0-299 (no approval needed)')
    p.add_argument('--audio-only', action='store_true', help='re-mix music/sounds and re-mux the last render')
    p.add_argument('--concurrency', type=int, default=8)

    p = cmd('voiceover', cmd_voiceover, 'text or script -> voice.wav in the cloned voice (+ segments and word timings)')
    p.add_argument('text', nargs='?')
    p.add_argument('--script')
    p.add_argument('-o', '--out', required=True)
    p.add_argument('--voice', help='voice profile in assets/voice/ (default: studio.json clone.voice)')
    p.add_argument('--ref', help='reference wav (default: the profile default)')
    p.add_argument('--lang')
    p.add_argument('--seed', type=int, default=7)
    p.add_argument('--cfg', type=float, help='speaker CFG (>1 = closer to the reference; default: profile or 1.5)')
    p.add_argument('--best-of', type=int, default=1, help='takes per line; keeps the best (2-3 for publishing)')
    p.add_argument('--temperature', type=float)
    p.add_argument('--gap', type=float, default=0.22, help='silence between lines (s)')
    p.add_argument('--check', action='store_true', help='transcribe the result and print it')
    p.add_argument('--no-align', action='store_true')
    p.add_argument('--no-rvc', action='store_true', help='skip the trained voice model')
    g = group('voice', 'your own recordings and the voice engine')
    p = cmd('import', cmd_voice_import, 'your recorded voiceover -> work/<name>/ voice.wav + words + sentences', g)
    p.add_argument('audio')
    p.add_argument('--name', required=True, help='project folder under work/')
    p.add_argument('--lang')
    p.add_argument('--prompt')
    p.add_argument('--train', action='store_true', help="also add the take to your clone's training set")
    p.add_argument('--voice', help='clone name for --train (default: studio.json clone.voice)')
    cmd('server', cmd_voice_server, 'start the local ZONOS3 voice server (leave it running while generating)', g).add_argument(
        'args', nargs=argparse.REMAINDER)

    g = group('clone', 'train a clone of YOUR OWN voice and face (consent first); see `reel clone status`', cmd_clone)
    p = g.add_parser('init', help="record the cloned person's consent")
    p.add_argument('name')
    p.add_argument('--consent', required=True, help='a sentence written by the person being cloned')
    p = g.add_parser('add', help='your videos/recordings -> clean vocals -> training set (resumable)')
    p.add_argument('name')
    p.add_argument('files', nargs='+')
    p = g.add_parser('voice', help='reference clips from the clean vocals (+ tuning with --real; needs reel voice server)')
    p.add_argument('name', nargs='?')
    p.add_argument('--real', nargs='*')
    p.add_argument('--lang')
    p = g.add_parser('train', help='train the voice model; resumes from the last checkpoint')
    p.add_argument('name', nargs='?')
    p.add_argument('--epochs', type=int, default=300)
    p.add_argument('--fresh', action='store_true', help='re-read the training set (after adding recordings)')
    g.add_parser('face', help='face library of clean talking-face stretches for lip-sync').add_argument('name', nargs='?')
    g.add_parser('status', help='what is done and the next command').add_argument('name', nargs='?')
    p = g.add_parser('export', help='one tar to move a clone to another machine (AirDrop/USB only)')
    p.add_argument('name', nargs='?')
    p.add_argument('-o', '--out')
    g.add_parser('import', help='import a clone bundle tar').add_argument('bundle')

    g = group('face', 'a lip-synced face video for a voiceover (needs a clone face library)', cmd_face)
    p = g.add_parser('drive', help='one framed face clip per sentence of voice.segments.json')
    p.add_argument('project')
    p.add_argument('--name', help='clone name (default: studio.json clone.face)')
    p.add_argument('--size', default='768x752')
    p.add_argument('--zoom', type=float, default=1.6, help='crop width / face width')
    p.add_argument('--eye', type=float, default=0.4, help='eye line height in the crop')
    p.add_argument('--only', help='use segments of this source reel only (one outfit/room)')
    p.add_argument('--exclude', nargs='*', default=[], help='segments to skip, as <reel>@<start s>')
    p = g.add_parser('lipsync', help='lip-sync every driving clip and join -> face_lipsync.mp4 (resumable)')
    p.add_argument('project')
    p.add_argument('--version', default='1.5', choices=['1.5', '1.6'])

    g = group('samples', 'reels you like, saved as private style references', cmd_samples)
    p = g.add_parser('add', help='save Instagram/YouTube/TikTok/X reels into samples/')
    p.add_argument('urls', nargs='+')
    p.add_argument('--name', help='style-first kebab name (single url)')
    p.add_argument('--cookies-from-browser', dest='cookies')
    p = g.add_parser('rename', help='rename a sample (video, sheet, catalog, presets)')
    p.add_argument('old')
    p.add_argument('new')

    p = cmd('tokens', cmd_tokens, 'tokens and $ per reel (--video <name>: by step)')
    p.add_argument('--video')
    p.add_argument('--refresh', action='store_true', help='download the price feed now')
    p = cmd('estimate', cmd_estimate, 'tokens, $ and context a new edit will need')
    p.add_argument('video', nargs='?')
    p.add_argument('--seconds', type=float)
    p.add_argument('--model', action='append')

    cmd('profile', cmd_profile, 'who this studio edits for (studio.json), as the agent sees it').add_argument('--json', action='store_true')
    p = cmd('init', cmd_init, 'write studio.json: name, language, captions, brand and defaults')
    p.add_argument('--name', dest='creator')
    p.add_argument('--handle')
    p.add_argument('--language', help='whisper code of your spoken language: en, hi, es, ...')
    p.add_argument('--vocabulary', help='names and jargon whisper should know')
    p.add_argument('--captions', help='how captions read, e.g. "English" or "romanized Hinglish"')
    p.add_argument('--style', help='default look (styles/<name>.json)')
    p.add_argument('--cta', help='end-card call to action')
    p.add_argument('--accent', help='brand accent colour, e.g. "#FFD84D"')
    p.add_argument('--voice', help='your clone name (assets/voice/<name>)')
    p.add_argument('--after-render', nargs='*', help='hooks: token-log publish-example git-commit git-push')
    p.add_argument('--force', action='store_true')
    cmd('doctor', cmd_doctor, 'what is installed, what is missing, how to fix it')
    cmd('assets', cmd_assets, 'download sounds and music (and anything missing) into assets/').add_argument('--force', action='store_true')
    cmd('docs', cmd_docs, 'regenerate the overlay tables in docs/COMPONENTS.md').add_argument('--check', action='store_true')
    g = group('oss', 'the open-source copy of this studio', cmd_oss)
    p = g.add_parser('export', help='a public copy as a fresh git repo (nothing private, nothing pushed)')
    p.add_argument('dest')
    p.add_argument('--url', required=True, help='the public repo URL, for the readme setup line')
    p.add_argument('--force', action='store_true')
    p.add_argument('--allow-dirty', action='store_true')

    g = group('eval', 'compare AI models on the same test edit (docs/TECHNICAL.md "Evals")', cmd_eval)
    p = g.add_parser('new-case', help='make a test case from an approved project')
    p.add_argument('id')
    p.add_argument('--from', dest='source', required=True)
    p.add_argument('--start', type=float, default=0.0)
    p.add_argument('--end', type=float)
    p.add_argument('--end-word', type=int)
    p.add_argument('--change', default='Change: make the captions smaller and remove the progress bar')
    p.add_argument('--title')
    p.add_argument('--reel')
    for name, help_ in (('start', 'manual run: prints the command and the replies to type'), ('run', 'one unattended run')):
        p = g.add_parser(name, help=help_)
        p.add_argument('case')
        p.add_argument('--model', required=True)
        p.add_argument('--effort')
    p = g.add_parser('batch', help='unattended runs of several models (or "all"), then judge + report')
    p.add_argument('case')
    p.add_argument('--models', nargs='+', required=True)
    p.add_argument('--effort')
    p.add_argument('--no-judge', action='store_true')
    p = g.add_parser('models', help='models you can evaluate, with prices')
    p.add_argument('--ids', action='store_true')
    p.add_argument('--refresh', action='store_true')
    p = g.add_parser('collect', help='after a manual run: log, $, files, score, report')
    p.add_argument('run')
    p.add_argument('--status', choices=['complete', 'no-render', 'aborted'])
    p.add_argument('--output')
    p = g.add_parser('score', help='re-score runs, or score any project against a case')
    p.add_argument('run', nargs='?')
    p.add_argument('--all', action='store_true')
    p.add_argument('--project')
    p.add_argument('--case')
    p = g.add_parser('judge', help='blind LLM judge')
    p.add_argument('run', nargs='?')
    p.add_argument('--all', action='store_true')
    p.add_argument('--force', action='store_true')
    p.add_argument('--model')
    p = g.add_parser('rate', help='blind human rating, 1-5')
    p.add_argument('case')
    p.add_argument('--rater')
    g.add_parser('report', help='rebuild evals/README.md and report.html')

    # content studio (docs/TECHNICAL.md "The Boring Content Studio dashboard")
    platforms = ['youtube_long', 'youtube_short', 'instagram_reel']
    p = cmd('dashboard', cmd_dashboard, 'The Boring Content Studio: the local dashboard on 127.0.0.1 (pipeline, packages, YouTube, mentor)')
    p.add_argument('--port', type=int, default=4750)
    p.add_argument('--no-open', action='store_true', help="don't open the browser")
    p.add_argument('--no-scheduler', action='store_true', help='no background sync, weekly review or reminders')
    x = p.add_mutually_exclusive_group()
    x.add_argument('--install', action='store_true', help='keep it running: macOS LaunchAgent / Linux systemd --user unit')
    x.add_argument('--uninstall', action='store_true')
    x.add_argument('--status', action='store_true')
    g = group('items', 'content items of the dashboard: list, add, import work/ projects, pre-publish checks', cmd_items)
    g.add_parser('list', help='every item with its platforms and status')
    p = g.add_parser('add', help='a new item (idea)')
    p.add_argument('title')
    p.add_argument('--platform', action='append', choices=platforms, help='repeatable; default youtube_long')
    p.add_argument('--account', default='', help='Instagram account, e.g. @theboringfounder')
    p.add_argument('--idea', default='')
    p.add_argument('--pillar', default='')
    p.add_argument('--project', default='', help='work/<name>')
    g.add_parser('import', help='work/*/plan.json + output/*.mp4 -> items (once per project)')
    p = g.add_parser('check', help='pre-publish checks; exits 1 when a required check fails')
    p.add_argument('item', type=int)
    p.add_argument('--platform', choices=platforms, help='default: every platform of the item')
    p = cmd('publish', cmd_publish, 'upload to YouTube (checks must pass) or mark an Instagram post as published')
    p.add_argument('item', type=int)
    p.add_argument('--platform', required=True, choices=platforms)
    p.add_argument('--schedule', help='YouTube: ISO time to go public, e.g. 2027-01-10T18:00 (local) or ...+05:30')
    p.add_argument('--privacy', choices=['private', 'unlisted', 'public'], help='YouTube without --schedule (default: Settings)')
    p.add_argument('--url', help='Instagram: the post URL')
    p.add_argument('--date', help='Instagram: YYYY-MM-DD (default today)')
    p.add_argument('--yes', action='store_true', help='confirm: nothing is published without it')
    p = cmd('thumbnail', cmd_thumbnail, 'a 1280x720 template thumbnail: face frame + <= 4 words + stamp (Remotion still)')
    p.add_argument('item', type=int)
    p.add_argument('--at', type=float, required=True, help='seconds into the video for the face frame')
    p.add_argument('--text', required=True, help='<= 4 words; *word* = accent colour')
    p.add_argument('--stamp', help='a grade or number, e.g. C or 7/10')
    p.add_argument('--side', choices=['left', 'right'], help='where the text goes (default: Settings)')
    p.add_argument('--choose', action='store_true', help='make it the chosen thumbnail')
    return ap


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return a.fn(a) or 0
    except ReelError as e:
        print(f'error: {e}', file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as e:
        cmd = ' '.join(map(str, e.cmd))[:160] if isinstance(e.cmd, (list, tuple)) else str(e.cmd)[:160]
        err = (e.stderr.decode(errors='ignore') if isinstance(e.stderr, bytes) else e.stderr or '').strip()[-600:]
        print(f'error: command failed (exit {e.returncode}): {cmd}' + (f'\n{err}' if err else ''), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
