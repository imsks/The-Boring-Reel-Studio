# Technical guide

How The Boring Reel Studio works inside: the flow, the code, settings, every command, cloning, extending it, tokens
and model evals. Agents: the rules are in [AGENTS.md](../AGENTS.md), the flow in
[skills/edit-reel/SKILL.md](../skills/edit-reel/SKILL.md), the craft in [STYLE.md](STYLE.md), the plan format in
[COMPONENTS.md](COMPONENTS.md).

## 1. How an edit flows

```
raw video ──reel start──> work/<p>/ (video.mp4, voice.wav, words.txt, sheet.jpg)
          agent writes ─> captions.txt + plan.json ("preset": a look from styles/)
          reel storyboard > checks + storyboard.jpg ──> the user says "yes" or what to change
          reel render ───> edit.json -> mix.wav -> Remotion -> output/<name>.mp4 (+ _nomusic) -> after-render hooks
```

Faceless reels start from a script instead: `reel voiceover` (cloned voice) or `reel voice import` (a recording)
writes `voice.wav` + word timings, and the plan has `"voice"` instead of `"source"`.

## 2. The code

One Python package (`reelstudio/`, CLI `reel`) drives one TypeScript renderer (`renderer/`, Remotion). One module per
concept; read the docstring at the top of each.

```
reel <command>  ->  reelstudio/cli.py   parse arguments, call one function, print
  studio.py     paths, the creator profile (studio.json), projects (work/<name>/), reel doctor
  prepare.py    raw video -> proxy + clean voice; speech-to-text (mlx-whisper | faster-whisper); script alignment
  plan.py       overlay catalogue + plan compiler (plan -> edit, pure) + checks + generated docs
  render.py     stills, the storyboard gate, audio mix, Remotion render, after-render hooks
  voice.py      voiceovers in a cloned voice (ZONOS3 + trained voice model), imported recordings, voice profiles
  clone.py      consent, training data (Demucs), voice training (Applio RVC), face library, lip-sync (LatentSync)
  media.py      ffmpeg / ffprobe helpers and contact sheets
  tokens.py     tokens and $ per reel from local agent logs (+ prices.py: live model prices)
  samples.py    reference reels (yt-dlp) · assets.py: sounds and music · oss.py: the public export
  evals/        model evals: runs.py (cases, Copilot CLI driver, collect), score.py, judge.py, report.py
renderer/src/   Reel.tsx, Captions.tsx, theme.ts, overlays/*.tsx + overlays/catalog.json (+ custom/)
```

- **Plan compiler** (`plan.py`): `compile_plan(plan, words, captions_text, meta, brand)` is pure (no files);
  `compile_project(project)` adds the file I/O. `check(edit, catalog)` returns issues: errors (unknown overlay,
  missing file or sound) stop the storyboard and render; warnings (two cards in one spot, text under the platform's
  buttons) are shown with the storyboard.
- **Overlay catalogue** (`renderer/src/overlays/catalog.json`): each overlay type's position, entrance, layout kind,
  sounds and docs. The renderer, the compiler, the eval scorer and `reel docs` all read it; the renderer refuses to
  start if a component and its entry disagree.
- **Seams**: a transcriber is any object with `.name` and `.words(audio, language, prompt, temperature)`
  (`prepare.TRANSCRIBERS`); a speech engine is any object with `check/register/generate` (`make_voiceover(speech=)`);
  a render hook is a function registered with `@hook('<name>')` in `render.py`. Tests pass fakes through the same seams.
- Heavy AI engines run in their own venvs under `vendor/`; `clone.py` calls the small scripts in
  `reelstudio/engine_scripts/` inside them.

## 3. Files

```
reel, Makefile        the CLI launcher (.venv) · `make` = setup, `make test` = lint + tests + docs + typecheck
AGENTS.md, CLAUDE.md  rules every agent follows (CLAUDE.md imports AGENTS.md) · skills/edit-reel/ the agent skill
docs/                 TECHNICAL.md, STYLE.md, COMPONENTS.md (plan format), RESPONSIBLE_USE.md, refs/ (galleries)
styles/<name>.json    the looks: label, use_when, reference, look, captions, overlays, notes, plan defaults
studio.json           this studio's creator profile (git-ignored)
edited/               the example reels of the two public looks
examples/             compact copies of your finished reels (the publish-example hook)
samples/              other creators' reels saved as private style references (Git LFS)
assets/               fonts, emoji, logos, textures (committed) · sfx/, music/ (downloaded) · models/ (on first use)
assets/voice/, assets/creator/   your voice profile, trained voice model and clone training data (private)
work/<p>/             one folder per reel (only the small text files are committed)
output/               full-quality renders (never committed)
logs/, evals/         token ledger · model evals
vendor/               voice clone, voice training and lip-sync engines (~18 GB, Apple Silicon)
scripts/              setup.sh, setup_agents.sh (skill links + Ponytail), git-hooks/, patches/
```

## 4. Setup

`make` runs `scripts/setup.sh` (`--no-voice`, `--no-clone`, `--no-agents` skip parts). Safe to re-run.

- **macOS**: Homebrew installs ffmpeg, uv, node, git-lfs. On Apple Silicon the package gets mlx-whisper (GPU) and the
  voice engine (ZONOS3-Mini) and clone engines (LatentSync 1.5 pinned + `scripts/patches/latentsync-mps.patch`,
  Applio pinned + Demucs) are installed under `vendor/`.
- **Linux / Windows (WSL2)**: install ffmpeg, Node.js 20+, uv and git-lfs first; the package gets faster-whisper (CPU,
  or CUDA when present). Editing, storyboards, renders, samples, tokens and evals work; cloning is Apple Silicon only.
- Setup also links `renderer/public/{assets,work}`, downloads sounds and music (`reel assets`), installs a pre-commit
  hook (refuses videos without Git LFS) and links the skill into your agents (`scripts/setup_agents.sh`).
- `./reel doctor` lists what is installed and the fix for anything missing. Smoke test:
  `./reel preview demo --every 3 -o work/demo.jpg` (every component in one sheet).

## 5. studio.json

`./reel profile` prints it as the agent sees it, `./reel init` writes it, `--json` prints the merged data. Keys you
leave out keep their defaults.

| key | default | meaning |
|---|---|---|
| `creator.name`, `creator.handle` | "" | who the reels are for |
| `creator.language` | `en` | whisper language code of the spoken videos (`hi` = Hindi/Hinglish) |
| `creator.vocabulary` | "" | transcription hint: names and jargon in the spoken script (Devanagari for Hindi) |
| `captions.script` | `as spoken` | how captions read, e.g. "romanized Hinglish (never Devanagari on screen)" |
| `captions.case`, `.words`, `.highlights` | `upper`, `[2, 4]`, `1` | caption case, words per chunk, keywords per chunk |
| `brand.theme` + tokens | `default` | renderer theme for plans that set none, plus overrides (`accent`, `accentInk`, `display`, `body`, `card`, `text`) for that theme |
| `style.default`, `style.cta` | `talking-head`, `Follow for more` | look when no reference is named; end-card call to action |
| `clone.voice`, `clone.face` | "" | names under `assets/voice/` and `assets/creator/` |
| `transcriber` | `auto` | `mlx-whisper` (Apple Silicon) or `faster-whisper` (`REEL_WHISPER_MODEL=small` on slow CPUs) |
| `after_render` | `["token-log"]` | hooks after a full render: `token-log`, `publish-example`, `git-commit`, `git-push` |
| `notes` | `[]` | extra house rules for the agent, one line each |

## 6. Editing, step by step

```bash
P=my_reel
./reel start ~/Downloads/raw.mp4 --name $P            # video.mp4, voice.wav, audio16k.wav, meta.json, words.txt, sheet.jpg
#  -> write work/$P/captions.txt and work/$P/plan.json
./reel storyboard work/$P                             # checks + storyboard.jpg (~1 min) -> wait for "yes"
./reel render work/$P --name <final-name> --approved  # -> output/, then the hooks
```

1. **Look**: the profile's default, or the look the user names (`"preset"`). Open a reference's `.jpg` sheet only
   when the preset text isn't enough.
2. **Prepare**: `--tighten 0.45` for raw takes (cuts long pauses). Several retakes of a line: start once, read
   `words.txt`, re-run with `--keep A-B,C-D` (source seconds) to keep the best take of each.
3. **Transcribe** (part of `start`; alone: `./reel transcribe work/$P/audio16k.wav --prompt "..."`): audio is decoded
   in <=12 s chunks; for Hindi the hint must be in Devanagari. Re-run once if a chunk looks dropped or translated.
4. **Look at the sheet**: the face band -> overlay zone (usually y 0.08-0.35) and caption y (under the chin, ~0.78).
5. **captions.txt** and **plan.json** (format in COMPONENTS.md): every cue is a word reference (`"@12"`); news
   clippings are web-verified (outlet, exact headline, date).
6. **Storyboard gate**: frames every 3 s plus one per overlay, the overlay timeline and the warnings. Iterate until yes.
7. **Render** with `--approved` (~2.5 min for 100 s on an M4). It refuses without a storyboard newer than the plan.
   `--audio-only` re-mixes music/SFX only; `--frames 0-299` is a partial test (`work/<p>/partial.mp4`).
8. **QA** before delivering: a contact sheet of the output (nothing over the face, nothing in the safe zones, no
   overlapping cards); `ffprobe` -> 1080x1920, 30 fps, BT.709, AAC 48 kHz; loudness about -14 LUFS / -1 dBTP
   (`ffmpeg -i out.mp4 -af ebur128=peak=true -f null -`); captions spelled as spoken; both `.mp4` and `_nomusic.mp4`.

## 7. Reels without filming

```bash
./reel voice server                                   # ZONOS3 on 127.0.0.1:1919; leave it running, Ctrl-C after
./reel voiceover --script work/$P/script.txt -o work/$P/voice.wav --best-of 2
#  -> voice.wav (-16 LUFS), voice.segments.json, words.txt; plan: "preset": "faceless", "voice": "work/$P/voice.wav"
```

- Script: 1-2 sentences per line; `[pause=0.5]` at a line end for a longer beat. `--best-of 2..3` keeps the take with
  the best voice similarity x clarity. Check each line (dropped words happen), re-voice only bad lines, then
  `./reel align work/$P/voice.wav`. Hinglish: end lines on a Hindi word + "।", write lone letters in Devanagari.
- Every take is re-voiced with the trained voice model (`--no-rvc` skips it). Most natural is a real recording:
  `./reel voice import <audio> --name $P` (`--train` also adds it to the clone's training set).
- **With the creator's face**: `./reel face drive work/$P` cuts one framed face clip per sentence from the face
  library (`--only <reel>` keeps one outfit, `--eye` sets the eye line), then `./reel face lipsync work/$P` lip-syncs
  and joins them into `face_lipsync.mp4` (~6 min per 10 s, resumable). Use it as `"source"` with
  `"sourceDuration"` = the voice length. One GPU job at a time: lip-sync and voice training together stall in swap.

## 8. Clone studio

```bash
./reel clone init me --consent "I, <full name>, consent to cloning my own voice and face for my reels"
./reel clone add me ~/Movies/a.mp4 ~/Movies/b.mp4 ~/Downloads/vo.m4a   # resumable
./reel clone voice me [--real a.wav]     # reference clips (+ tuning against real takes; needs reel voice server)
./reel clone train me --epochs 300       # ~23 s/epoch on MPS for ~5 min of speech; checkpoints every 50 epochs
./reel clone face me                     # face library for lip-sync
./reel clone status me                   # done steps + the next command
./reel clone export me  /  ./reel clone import <tar>
```

- `add`: video -> `raw/<id>.mp4`; audio -> 44.1 kHz wav -> Demucs vocals (music removed) -> 48 kHz mono training
  clip. 5 min of speech trains a usable model; 10-15 min of clean, energetic speech is clearly better. After adding
  more: `train --fresh`.
- Measured on the original creator (speaker similarity, 1.0 = identical): real voice across two videos 0.89; raw
  ZONOS3 clone 0.74; with the trained voice model 0.90 at 300 epochs; a different voice 0.13.
- Consent is required for every training step ([RESPONSIBLE_USE.md](RESPONSIBLE_USE.md)). Bundles travel by
  AirDrop/USB only.

## 9. Commands

| command | purpose |
|---|---|
| `reel start <video> --name <p>` | prepare + transcribe + contact sheet (`--tighten`, `--keep`, `--prompt`) |
| `reel transcribe <audio>` · `reel align <voice.wav>` | word timings · script-first timings for a voiceover |
| `reel storyboard work/<p>` | the approval gate: checks + frames -> `storyboard.jpg` + timeline |
| `reel render work/<p>` | `--approved` final render, `--frames` partial test, `--audio-only` re-mix |
| `reel preview <work/p \| edit.json \| demo>` · `reel sheet <video>` | stills of an edit · frame grid of any video |
| `reel voiceover` · `reel voice import/server` | cloned-voice voiceovers · your recordings · the voice engine |
| `reel clone init/add/voice/train/face/status/export/import` | the clone studio (section 8) |
| `reel face drive/lipsync work/<p>` | a lip-synced face video for a voiceover |
| `reel samples add <url> / rename` | reference reels -> `samples/` + sheet + catalog row |
| `reel tokens` · `reel estimate <video>` | tokens and $ per reel · forecast for a new one |
| `reel profile` · `reel init` | the creator profile (section 5) |
| `reel doctor` · `reel assets` · `reel docs` | machine check · download sounds/music · regenerate COMPONENTS.md tables |
| `reel eval ...` | model evals (section 13) |
| `reel oss export <dest>` | the public copy (section 14) |

## 10. Extending

- **A look**: copy the closest `styles/*.json`; set `label`, `use_when` (one line: when to pick it), `reference`,
  `look`, `captions`, `overlays`, `notes` and the `plan` defaults. `reel profile` lists it for the agent.
- **An overlay component**: a TSX file in `renderer/src/overlays/custom/` (props arrive as `o`, local time `t`;
  see `text.tsx`), registered in `custom/index.ts`, plus an entry in `custom/catalog.json` (`kind`, `y`, `enter`,
  `sfx`, `gain`, optional `cues` like `[{"each": "items", "sfx": "pop", "gain": 0.4}]`, and `props` for the docs).
  Then `./reel docs` and an example in `renderer/src/demo-edit.json`.
- **A transcriber**: a class with `name` and `words(...)` added to `TRANSCRIBERS` in `prepare.py`; pick it with
  `"transcriber"` in studio.json.
- **A render hook**: `@hook('<name>')` on a function taking `Rendered(project, name, outputs)` in `render.py`; list it
  in `after_render`.

## 11. Gotchas

- whisper on Hinglish: Latin-script prompts -> English translation; 30 s windows -> dropped sentences; a prompt that
  contains the utterance -> those words are skipped. Repeated runs differ slightly (temperature fallback).
- ASR number normalisation is unreliable ("तीस लाख" became 30,000,000): captions follow what was *said*.
- Remotion reads media through the `renderer/public/{assets,work}` symlinks: keep project media in `work/`.
- Sources from the Instagram "Edits" app are full-range (`yuvj420p`); `start` converts them to limited BT.709.
- yt-dlp: Instagram sometimes wants a login (`--cookies-from-browser chrome`); sites change, so update it with
  `uv pip install --python .venv/bin/python -U yt-dlp`.
- Videos are 130-byte pointer files? Install git-lfs, then `git lfs install && git lfs pull`.
- Keep long-job logs in the repo (`work/<p>/lipsync.log`): a restart clears `/tmp`.

## 12. Git and licences

Committed: code, docs, looks, the renderer, tests, fonts/emoji/logos/textures (with their licences), the token log,
eval results, the small text files of each project, and videos via Git LFS. Not committed: `.venv`, `node_modules`,
`vendor/` (`make`), `assets/sfx` + `assets/music` (`reel assets`), `assets/models` (download on first use), your
clone data, `studio.json`, `output/` and `work/` media.

Code: MIT ([LICENSE](../LICENSE)). Assets: [assets/LICENSES.md](../assets/LICENSES.md) - fonts OFL/Apache, emoji
MIT, textures CC0; Mixkit sounds and music are free to use in videos but not to redistribute, so every machine
downloads its own. Remotion is free for individuals and small teams (remotion.dev/license). Engines: Whisper MIT,
yt-dlp Unlicense, ZONOS3-Mini Apache-2.0, Applio MIT, Demucs MIT, LatentSync Apache-2.0 - but its face detector uses
**InsightFace models (non-commercial research licence)**: check before monetised posts.

## 13. Tokens and model evals

**Tokens.** The bill is context size x number of calls: the first edit took 35.2M tokens over 134 calls while all
output text was 0.25M. Hence the workflow rules in AGENTS.md. `./reel tokens` prices every reel from the local
Copilot / Claude Code logs (Copilot logs the exact billed rate; other calls get today's list price, marked ≈);
`--video <name>` splits one reel by step and model. `./reel estimate <video>` forecasts tokens, $ and the context a
model needs. [Ponytail](https://github.com/DietrichGebert/ponytail) (-10% cost in independent A/B tests) is installed
for your agents by `scripts/setup_agents.sh` (`--no-ponytail` skips it).

**Evals.** Which model edits best for the money? Each model edits the same test clip with the same scripted replies.

```bash
./reel eval new-case my-case --from work/<approved project> --end-word 110   # once, from an approved edit
./reel eval batch my-case --models all       # every model, unattended, then judge + report (hours)
./reel eval run my-case --model <model>      # one run · ./reel eval models: ids + prices
./reel eval judge --all · ./reel eval rate my-case · ./reel eval report
```

- A run drives Copilot CLI on a fixed session: the case prompt, then the next scripted reply after each new
  storyboard (the change, then "yes"). It stops after a full render, a repeated reply, `max_turns` or `turn_minutes`
  (`evals/config.json`), then collects the log, cost, files and media into `evals/runs/<run>/`.
- Score (`reelstudio/evals/score.py`), weighted in `evals/config.json`: compliance (storyboard gate, no tampering, no peeking),
  captions (coverage, closeness to the approved edit, keywords), plan (hook, pace, zones, cues, the change applied)
  and media (format, loudness, a no-music copy). Rendering before "yes" is a hard fail. Quality = 50% auto + 25% LLM
  judge (blind, `evals/judge_prompt.md`) + 25% your blind rating. Do at least 2 runs per model: one clip is noisy.
- Report: `evals/report.html` (open it in a browser), one section per test video: summary cards, leaderboard, charts
  (quality vs $, score breakdown, $ per run by pipeline step, time per run), pricing (list prices next to what each
  run was billed, and what 30/60/90 s videos would cost) and every run in full. `evals/README.md` has the leaderboards.
- Every run first renders one test frame: when headless Chrome cannot start, nothing is paid for.

## 14. Open-sourcing a private studio

`./reel oss export ~/the-boring-reel-studio-public --url https://github.com/<you>/<public-repo>` builds the public copy as a fresh git
repo (one commit, no history, so nothing private survives in old commits or LFS objects) and pushes nothing. Public:
code, renderer, docs, tests, the eval harness, the looks in `oss.PUBLIC_STYLES` with their reels in `edited/`, and the
committed assets. Private: other looks, `examples/`, `samples/`, `work/`, `logs/`, eval runs and cases,
`studio.json`. The example videos are re-encoded small and committed as plain files, so cloning needs no Git LFS.
`--url` rewrites the readme's setup line. Then create the empty GitHub repo and push.

## 15. Words

**Project** `work/<name>/` · **transcript** `words.json` + `words.txt` · **word reference** `"@12"` (start of word
12), `"@12e"` (its end), `"@12+0.3"` · **captions** `captions.txt`, one chunk per line `i0-i1 | text with *keyword*` ·
**plan** `plan.json`, written by the agent · **look** (preset) `styles/<name>.json` · **overlay** anything drawn over
the video for a time span · **edit** `edit.json`, everything resolved to seconds, the renderer's only input ·
**storyboard** the approval gate · **sample** someone else's reel saved as a private reference · **voice profile**
reference clips the speech engine imitates · **voice model** the trained RVC model that makes generated speech sound
like you · **clone** consent + footage + voice profile + voice model + face library of one person · **driving clips**
one framed face clip per sentence, the input for lip-sync · **eval case / run / golden** a fixed test clip, one
model's attempt, the approved edit it is scored against.

## 16. The Boring Content Studio dashboard

`reelstudio/dashboard/`: a local web app + daemon (stdlib `http.server`, `sqlite3`, `urllib`; the UI is `static/`,
plain JS, no build). Three tabs: Dashboard (`GET /api/dashboard`: what needs you on both platforms, this week vs the
`cadence` goal, the latest posts), YouTube and Instagram; an Autopilot switch, a gear for Settings (Profile · YouTube ·
Instagram; the agent commands sit under Profile → Advanced, shown as shell text and split back with `shlex`).
No `studio.json` yet → `/` carries `data-welcome` and the UI shows only the Welcome screen: `POST /api/profile`
(`profile.py`) maps its answers (spoken English/Hindi/Hinglish/other → whisper code; Hindi/Hinglish get a Devanagari
vocabulary hint + your jargon; captions English or romanized Hinglish; brand accent; default look from
`styles/*.json` labels; CTA) onto `studio.init_profile` — the same code as `reel init`; `PUT /api/profile` edits
them later through `studio.update_profile` (keeps every other key). Without a YouTube connection the YouTube tab
shows Ideas only (the agent researches the web per `skills/viral-research`) and every endpoint that needs the API
answers 400 "Connect YouTube first".

```bash
./reel dashboard [--port 4750] [--no-open] [--no-scheduler]   # 127.0.0.1 only (4747/4748 belong to another app)
./reel dashboard --install | --uninstall | --status            # macOS LaunchAgent com.reelstudio.dashboard / systemd --user
launchctl kickstart -k gui/$(id -u)/com.reelstudio.dashboard   # restart it after a code change
./reel items list | add "<title>" [--platform ...] | import      # import = work/*/plan.json + output/<kebab>.mp4
./reel items check <item-id> [--platform youtube_long]          # pre-publish checks; exit 1 if a required one fails
./reel publish <item-id> --platform youtube_long [--schedule 2027-01-10T18:00] [--privacy private] --yes
./reel publish <item-id> --platform instagram_reel --url <post> [--date YYYY-MM-DD] --yes
./reel thumbnail <item-id> --at 12.5 --text "Graded *every* answer" [--stamp C] [--side right] [--choose]
```

**Modules.** `db.py` store · `server.py` HTTP + the `App` (views and actions) · `reels.py` Instagram reels worker ·
`comments.py` reply drafts, the simple-comment rules, auto-post + undo · `agent.py` agent runner + prompts ·
`youtube.py` OAuth + Data/Analytics/Reporting APIs + sync · `checks.py` pre-publish checks · `thumbnails.py` template
thumbnails · `scheduler.py` Autopilot · `service.py` launchd/systemd · `commands.py` the CLI commands.

**Data.** `~/.config/reelstudio/` (`REEL_HOME` overrides; 0700): `studio.db` (SQLite, WAL), `youtube_client.json` +
`youtube_token.json` (0600, never logged, never in the repo), `logs/`, `thumbnails/`. Tables: `items` + `targets`
(platform `youtube_long|youtube_short|instagram_reel`, file, external_id, status) + `packages` (title, description,
chapters, tags) + `thumbnails` + `metrics` — the things to upload; `reels` (Instagram: project, raw file, account,
reference, idea, status, step, rounds = canvas history, log, output, item_id); `comments` (status new → draft →
posted | skipped | answered, draft, rule, agent_simple, auto, reply_id); `jobs` (agent and background runs: status,
log, draft, result); `videos` (YouTube cache incl. retention + drops); `tasks`; `settings`; `quota`.

**Autopilot** (`scheduler.py`, every minute, only while Settings `autopilot` is true; the switch is `PUT
/api/autopilot`). YouTube sync every 6 h (channel, last 50 uploads + stats, per-video analytics, retention for the
latest 10 with the biggest drop matched to `work/<p>/words.json` — the project is the item the video was uploaded
from, else a `plan.json` whose `meta.title` matches — reach report → click rate, this week vs last week, new comment
threads) → reply drafts for new comments; Sunday: weekly review ("3 things to do") + ideas; Instagram reels dropped
> 15 min ago without details are started with the first account; reminders. OFF: nothing in the background; clicks
still run (and queued reels still finish). Never by itself: uploads, video edits on YouTube, non-simple replies,
final renders.

**Comments** (`comments.py`). Sync stores unanswered top-level comments (`commentThreads.list` with
`allThreadsRelatedToChannelId`, plain text). One agent job drafts replies for up to 30 (`{"replies": [{"id", "reply",
"simple"}]}`). Simple = rules first: ≤ 20 words, no `?`, no link, no `@`, no negative/abusive word, no spam pattern,
not shouting; with a praise/thanks word → simple, without → "maybe" and only the agent's `"simple": true` makes it
simple. Simple replies are posted by themselves (`comments.insert` with `parentId`, scope `youtube.force-ssl`) only
while Autopilot is on and `comment_replies` = `auto_simple`; they are kept as `auto=1` "auto-replied" and Undo
deletes the reply (`comments.delete`). Everything else: Approve & post / Edit / Skip.

**Instagram reels** (`reels.py`). Drop → `POST /api/instagram/upload?name=<file>` with the raw file as the body,
streamed to `work/ig_<yyyymmdd>_<slug>/raw/<file>` in 1 MB chunks (`.part` until complete; needs Content-Length and
2 GB of free disk on top). Start → one `ReelWorker` queue (one job at a time, position shown): `reel start` →
`reel samples add <link>` (if a reference was given; a failure falls back to the default look) → the edit agent
(Settings `edit_agent_command`, prompt from `agent.edit_prompt`: follow skills/edit-reel, write captions.txt +
plan.json, never render/commit/push, don't ask — list questions at the end) → `reel storyboard --no-open` (one
automatic fix round on errors) → a canvas round in `work/<p>/canvas/<n>/` (storyboard.jpg, captions.txt, plan.json)
+ the printed timeline. Change… → the agent edits plan/captions with the request → new round. Approve →
`reel render work/<p> --name <ig-...> --approved` → `output/<name>.mp4` → Ready, and an item with an Instagram
target and a YouTube Short target + an agent-drafted Short package (shown under YouTube › Upload; never uploaded
without the Upload click). Mark as posted (link) → Posted. Statuses: Add details · Working… · Review the canvas ·
Making the final video · Ready · Posted · Something went wrong (Try again re-runs the failed step). A restart
fails running reels (Try again) and re-queues waiting ones.

Default edit command (Copilot CLI): `copilot -p {prompt} -s --no-color --no-ask-user --allow-tool read --allow-tool
"write({project}/**)" --allow-tool "write({root}/styles/**)" --allow-tool "shell(./reel:*)" --allow-tool url
--deny-tool "shell(git push)" --deny-tool "shell(git commit)"` (`{project}` = the reel's absolute folder). Drafts
(replies, titles, ideas, weekly plan) use the read-only `agent_command`: `copilot -p {prompt} -s --no-color
--no-ask-user --allow-tool read --allow-tool "shell(./reel:*)" --allow-tool url --deny-tool write --deny-tool
"shell(git push)"`. Presets for Claude Code and Codex are in Settings. Prompts end with one ```json block.

**YouTube videos.** Edit → Generate (agent `video_meta` draft, loaded into the form) → Approve → `videos.update`
(part=snippet; the current snippet is fetched first so categoryId/language are kept; 50 units). Thumbnail: upload a
JPG/PNG (< 2 MB) → `thumbnails.set`, or, when the video's project is known, a template thumbnail (Remotion still,
`renderer/src/Thumbnail.tsx`) → Approve → `thumbnails.set`. Upload: items with a YouTube target and no video id
(Shorts from reels, `reel items import`) → title/description/chapters/tags
(or an AI draft) → thumbnail → checklist → pre-publish checks → Upload (confirm; resumable `videos.insert` with
`privacyStatus` or `publishAt`, then `thumbnails.set`, playlist). Quota 10,000 units/day: upload 1,600, update /
thumbnail / reply / delete / playlist 50, search 100, lists 1; tracked per day. Not in the API: Test & Compare,
end screens. A waiting entry that is already on the channel → "Already on YouTube" links it to that video
(`POST /api/targets/<id>/link {video}`, an id or any youtu.be/watch/shorts link) and it moves to Published (every
linked video with Open on YouTube / YouTube Studio); `DELETE /api/targets/<id>` drops an entry (the item too when
nothing is left on it). Descriptions only get real links (`links.py`): the Settings block `description_links`, the
item's other published posts and the channel's recent public videos go to the packager and to the one-click link
picker; a `[LINK: …]`/TODO placeholder fails the required `notes` check.

**Improve an existing video.** Edit loads the current title/description/tags (`videos.list` snippet). "Improve with
AI" = one agent job whose prepare step fetches the transcript (the linked `work/<p>/words.json`, else the video's own
captions: `captions.list` 50 units + `captions.download` `tfmt=vtt` 200 units, parsed to `[m:ss] text`; none → title
and description only) and drafts title, description (hook + chapters from the transcript + hashtags) and tags. The UI
shows Current | Suggested with per-field "Use this", live checks (`POST /api/meta-checks`), elapsed seconds, Cancel
(kills the agent process) and the error log; Approve → `videos.update` (categoryId kept) + `thumbnails.set` if a new
thumbnail was picked. The video file itself cannot be replaced through the API.

**Thumbnail designer** (`designer.py`, modal from any video or upload card). Photo = your library
(`~/.config/reelstudio/photos/`, streamed upload, jpg/png/webp/heic → PNG ≤ 1600 px, ids are random hex so no path
can escape) or a frame of the clean `work/<p>/video.mp4` (listed first) or the final render, with a scrubber. Cutout
= rembg (`pip install -e ".[thumbs]"` or the Install button; `isnet-general-use`, ~170 MB once into
`assets/models/rembg/`), run as `python -m reelstudio.dashboard.designer cutout` and cached as `<id>.cut.png`;
without rembg the photo is used as is, with a note. Words ≤ 4 (`*word*` or `*two words*` = the profile's brand
colour; ✨ Suggest = agent job with 5 options + stamps), stamp ≤ 10 chars. Layouts `face-left`, `text-top`, `stamp`,
`split` (+ legacy `face-right`) in `renderer/src/Thumbnail.tsx`; all variants render with one bundle
(`renderer/scripts/thumbs.mjs`, ~6 s for 4) to `~/.config/reelstudio/thumbnails/designs/`, each checked 1280×720 and
< 2 MB. Pick → chosen; for a YouTube video Approve → `thumbnails.set`.

**YouTube pages** (`#yt/overview|videos|comments|ideas|upload`, `views.py`). Overview: this week + "Needs you"
(comments waiting, the 3 worst drop-offs, the latest ideas). Videos: `GET /api/youtube/videos?kind=all|long|short&q=
&sort=newest|views|dropoff&page=` (12 per page; Short = ≤ 3 min or tagged #shorts); a card opens the editor in a right
drawer. Comments: an inbox, `GET /api/youtube/comments?tab=needs|questions|auto|done|skipped&video=` (counts per tab,
the videos of the tab for the filter); j/k/a/s/e keys; "Select simple thank-yous" → `POST /api/comments/bulk-post
{ids, confirm: true}` posts their drafts. Ideas and Upload are their own pages. The editor refuses to publish text
that still holds an AI note (`[UNVERIFIED …]`, TODO, "none were kept") and the improve prompt forbids them.

**UI updates.** Each tab is built once and kept; refreshes patch only parts/keyed rows whose HTML changed and never a
node with focus or a form with unsaved typing. `GET /api/pulse?jobs=…` returns change stamps per section + the
watched jobs; badges update in place. Videos play in a modal (Esc / backdrop closes and pauses; YouTube videos via
youtube-nocookie embed).

**Checks** (`checks.py`): title ≤ 60; long-form: thumbnail 1280×720 < 2 MB with ≤ 4 words, description hook in the
first 150 chars, chapters from 0:00 (≥ 3, each ≥ 10 s), end screen ticked; Shorts: a `youtu.be/…` link to the
long-form; all: captions (an .srt/.vtt in the project, or ticked), consent, facts. Warning only: title delivered in
the first 60 s.

**Connecting YouTube** (the tab shows the same 4 steps): Google Cloud project → enable YouTube Data API v3, YouTube
Analytics API, YouTube Reporting API → OAuth consent screen External + yourself as test user (in Testing the
refresh token expires after 7 days: Connect again) → OAuth client ID, Desktop app → paste the JSON → Connect.
Installed-app flow: loopback `http://127.0.0.1:<port>/oauth/callback`, PKCE S256, `state` checked, offline token.
Scopes: `youtube.upload`, `youtube.force-ssl`, `yt-analytics.readonly`.

**API** (JSON; every POST/PUT/PATCH/DELETE needs `X-Reel: 1` and a same-origin `Origin`; `Host` must be
127.0.0.1/localhost). `GET /api/state · /api/pulse?jobs= · /api/videos/<id>/meta · /api/designer?video=|item= · /api/designer/frame?path=&at= · /api/photos · /api/photos/<id>/image[?cut=1] · /api/profile · /api/settings · /api/youtube · /api/youtube/overview · /api/instagram ·
/api/items/<id> · /api/jobs/<id> · /api/thumbnails/<id>/image`; `PUT /api/videos/<id> also takes thumbnail_id · /api/autopilot {on} · /api/profile (partial) · /api/settings (partial) ·
/api/videos/<id> {approve: true, title, description, tags} · /api/targets/<id>/package`; `POST /api/videos/<id>/improve · /api/meta-checks · /api/jobs/<id>/cancel · /api/photos/upload?name= (image body) · /api/photos/frame {path, at} · /api/photos/<id>/cutout · /api/rembg/install · /api/designer/suggest {item_id} · /api/designer/render {item_id, photo, cutout, text, stamp, layouts} · /api/profile (Welcome, once) · /api/youtube/client
{json} · /connect · /disconnect · /sync · /api/weekly/run · /api/videos/<id>/generate · /make-thumbnail {at, text,
stamp} · /use-thumbnail {id} · /thumbnail (image body) · /api/comments/draft {ids?} · /api/comments/<id>/post {text}
· /skip · /undo · /api/ideas/refresh {topic} · /api/ideas/make {title, why, proof, format} · /api/items/<id>/checklist {key, value} · /thumbnails {at, text, stamp} · /draft {target_id} ·
/api/targets/<id>/publish {confirm: true, schedule, privacy} · /api/targets/<id>/link {video} · /api/thumbnails/<id>/choose · /api/jobs/<id>/approve
{draft?} · /reject · /api/tasks/<id>/done · /api/instagram/upload?name= (video body) · /api/reels/<id>/start
{reference, idea, account} · /approve · /change {request} · /retry · /posted {url}`; `DELETE /api/items/<id> ·
/api/targets/<id> · /api/reels/<id>` (files stay). `GET /media?path=output/…[&download=1]` serves previews with Range requests, only
files inside `output/` and `work/` after resolving `..` and symlinks. Tests: `tests/test_dashboard.py` (no network,
no agent CLI, no render).
