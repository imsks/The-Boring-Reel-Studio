# Technical guide

Everything behind the [readme](../readme.md): how an edit flows, setup details, every tool, what is in git, token
savings and costs, model evals, and open-sourcing.

> **Agents:** the rules are in [AGENTS.md](../AGENTS.md) (storyboard gate, style presets, token diet) and the flow in
> the `edit-reel` skill ([skills/edit-reel/SKILL.md](../skills/edit-reel/SKILL.md)). Style decisions come from
> [STYLE.md](STYLE.md) and `styles/*.json`; component props from [COMPONENTS.md](COMPONENTS.md). The user's
> prompts are in the readme's "Things you can say".

## 1. How an edit flows

Turns a raw vertical video (or just a script) into a finished Instagram reel in the creator's house style - or in
the style of any reference reel: Hinglish captions, synced overlays (newspaper clippings, logos, stats, mock UIs,
emoji illustrations), punch-in zooms, sound design, music bed, and an end card - plus **automated voiceover in the
creator's cloned voice** for faceless reels. Everything runs locally on Apple Silicon; the user approves a
storyboard before anything is rendered.

What happens on "Edit ...": prepare + transcribe -> captions + plan -> **storyboard** (`work/<p>/storyboard.jpg`,
frames every 3 s + one per overlay, opens in Preview) -> you say `yes` or what to change -> render -> `output/<name>.mp4`
(+ `_nomusic`), a compact copy in `examples/`, a row in `logs/token_usage.csv`, commit + push.

Looks (`"preset"` in plan.json; each reference video has a same-name `.jpg` contact sheet):

| preset | reference | look |
|---|---|---|
| `tech-talking-head` (default) | [edited/tech-talking-head.mp4](../edited/tech-talking-head.mp4) · [sheet](../edited/tech-talking-head.jpg) | bold-caps Hinglish captions, hook + step chips, cards/logos/clippings above the head, zoom cuts, SAVE THIS end card |
| `aipm-faceless` | [edited/aipm-faceless.mp4](../edited/aipm-faceless.mp4) · [sheet](../edited/aipm-faceless.jpg) | no face, grid background, framework/pills screens, cloned voiceover |
| `cinematic-3d-documentary` | [samples/cinematic-3d-documentary.mp4](../samples/cinematic-3d-documentary.mp4) · [sheet](../samples/cinematic-3d-documentary.jpg) · [example](../examples/fde-day01-tokens-context-window.jpg) · plan `work/fde_day01_tokens/` | faceless: `space` backdrop with film grain + vignette, extended letter-spaced titles that track in, metallic gold numbers, red failures, violet mono kickers; hand-projected 3D (`globe` planet / embedding cloud, `pages`) and data graphics (`tokens`, `window`, `bars`, `turns`, `chunks`, `tree`, `curve`), `cine` captions, cloned voiceover (§5) |
| `quote-card-small-captions` | [samples/quote-card-small-captions.mp4](../samples/quote-card-small-captions.mp4) · [sheet](../samples/quote-card-small-captions.jpg) | small sentence-case captions above a quote image card |
| `photo-row-serif-title` | [samples/photo-row-serif-title.mp4](../samples/photo-row-serif-title.mp4) · [sheet](../samples/photo-row-serif-title.jpg) | row of 3 photos + serif quote title on top, tiny pill captions |
| `plain-centered-captions` | [samples/plain-centered-captions.mp4](../samples/plain-centered-captions.mp4) · [sheet](../samples/plain-centered-captions.jpg) | only small plain captions, nothing else |
| `split-screen-explainer` | [samples/split-screen-explainer.mp4](../samples/split-screen-explainer.mp4) · [sheet](../samples/split-screen-explainer.jpg) · [2nd reference](../samples/split-screen-explainer-binary.jpg) | tech explainer: paper panel with Anton titles + mono tags on top, face below, full-screen paper/dark diagram scenes, no captions |
| `paper-face-split` | [samples/paper-diagram-explainer.mp4](../samples/paper-diagram-explainer.mp4) · [sheet](../samples/paper-diagram-explainer.jpg) · [example](../examples/jensen-returns-nvidia-face.jpg) | no filming: linen-paper panel (serif titles, tags, stats, checklists, highlighted clippings) on top, the creator's lip-synced cloned face below, karaoke pills on the seam (§5) |
| `paper-diagram-explainer` | [samples/paper-diagram-explainer.mp4](../samples/paper-diagram-explainer.mp4) · [sheet](../samples/paper-diagram-explainer.jpg) · plans `work/workshop_ad/` (+ bold `work/workshop_ad_v2/`) | filmed face in a taped photo-print card on linen paper that glides between layouts (`source.frame`), italic serif key phrases with a yellow highlighter, ink karaoke line on top, white paper tags / `flow` diagrams below the card, `comment` CTA |
| `title-face-micro-animations` | [samples/title-face-micro-animations.mp4](../samples/title-face-micro-animations.mp4) · [sheet](../samples/title-face-micro-animations.jpg) · plan `work/hcw_day02_v3/` | calm series explainer: white Inter title + 'Day N' pill on a dark page, camera as a rounded 16:9 card (`source.frame`), `minimal` captions under it, one `micro` line-art micro-interaction scene at a time below (word-cued `steps`, `renderer/src/overlays/micro.tsx`), `sfxDefaults` false + a few hand-placed clicks, 'Next: …' title in the tail |

More samples: [samples/README.md](../samples/README.md). Finished reels: [examples/README.md](../examples/README.md).

## 2. Folder map

```
AGENTS.md, CLAUDE.md  rules every agent follows (CLAUDE.md just imports AGENTS.md)
skills/edit-reel/     the agent skill; tools/setup_agents.sh links it into ~/.agents, ~/.claude, ~/.cursor
docs/STYLE.md         house style rules (format choice, layout, captions, overlays, sound, ethics)
docs/COMPONENTS.md    plan.json / captions.txt reference for every overlay type
docs/refs/            component gallery sheet
styles/<name>.json    style presets ("preset": "<name>"): look, caption rules, overlay recipe, plan defaults
samples/              other creators' reference reels + .jpg sheets + README catalog (Git LFS, private refs)
edited/               the creator's own finished reels + .jpg sheets (Git LFS)
examples/             reels made with this pipeline: compact copies + sheets + README (Git LFS)
logs/token_usage.csv  tokens + $ per edited video (tools/tokens.py); logs/runs/<video>.json: per step and model
evals/                model evals (§13): config.json, judge_prompt.md, cases/<id>/, runs/<run>/, README.md, report.html
assets/               fonts, sfx, music, emoji, logos, textures, whisper models, voice profile (see LICENSES.md, manifest.json)
assets/voice/theboringfounder/   cloned-voice references + trained RVC model in rvc/ (private; never upload anywhere)
assets/creator/theboringfounder/ clone training data: raw/ reels, vocals/ (Demucs), rvc_dataset/, face_library.json (private)
tools/                python + shell pipeline (below)
tools/patches/        local fixes applied to vendor/ engines by tools/setup_clone.sh
renderer/             Remotion (React) renderer: src/overlays/* components, src/Captions.tsx, src/Reel.tsx
vendor/zonos3/        local voice-clone TTS engine (ZONOS3-Mini, Apache-2.0) - created by tools/setup_voice.sh
vendor/latentsync/    lip-sync engine (LatentSync 1.5, MPS fork) - created by tools/setup_clone.sh
vendor/applio/        voice-model training + conversion (Applio RVC, MIT) - created by tools/setup_clone.sh
work/<project>/       per-video working folder (proxy, transcript, plan, edit.json, storyboard, mixes) - scratch
output/               full-quality renders: <name>.mp4 (+ <name>_nomusic.mp4) - not in git
```

## 3. Setup (any Apple Silicon Mac)

```bash
brew install git-lfs && git lfs install        # once per machine, before cloning: videos are stored in Git LFS
git clone https://github.com/imsks/video-editing.git ~/Documents/Codebase/Personal/video-editing
cd ~/Documents/Codebase/Personal/video-editing
tools/setup.sh                 # --no-voice skips the ~10 GB voice-clone engine, --no-clone the ~8 GB face/voice-training engines, --no-agents skips skills/plugins
tools/clone_bundle.sh import ~/Downloads/theboringfounder-clone-*.tar   # private voice model + face library (AirDropped from the old Mac)
python3 tools/preview.py demo --every 3 -o work/demo.jpg     # smoke test: component gallery stills
```

The first clone downloads ~0.8 GB of reference and example videos (it grows with every saved sample). `tools/setup.sh` installs everything: Homebrew
`ffmpeg`, `uv`, `node`, `git-lfs`; the Python tools venv (`.venv`: mlx-whisper, yt-dlp, ...); renderer deps
(`renderer/node_modules` + headless Chrome); all assets (`tools/fetch_assets.py`); the voice engine
(`tools/setup_voice.sh`, ~10 GB); the face lip-sync + voice-training engines (`tools/setup_clone.sh`, ~8 GB:
LatentSync 1.5 pinned + `tools/patches/latentsync-mps.patch`, Applio pinned + base models); and the agent setup (`tools/setup_agents.sh`: skill links + Ponytail for Claude
Code, Copilot CLI/VS Code, Cursor and Codex - whichever are installed). This ffmpeg build has **no drawtext/subtitles
filters** - all text is rendered by Remotion. The private voice profile, trained voice model and face library are not
in git: `tools/clone_bundle.sh export` on the old Mac, AirDrop the tar, `tools/clone_bundle.sh import <tar>` here (or
rebuild them, §6). Homebrew installs run with `HOMEBREW_NO_INSTALL_UPGRADE=1` so an outdated Command Line Tools
install doesn't block them. What is and isn't in git: [§10](#10-whats-in-git).

## 4. Talking-head workflow

```bash
cd ~/Documents/Codebase/Personal/video-editing
P=my_reel                                            # short snake_case project name
python3 tools/prepare.py ~/Downloads/raw.mp4 --name $P            # proxy video.mp4, voice.wav, audio16k.wav, meta.json
.venv/bin/python tools/transcribe.py work/$P/audio16k.wav --lang hi --prompt "<Devanagari sentence + jargon>"
python3 tools/contact_sheet.py work/$P/video.mp4 -o work/$P/sheet.jpg --every 4 --cols 9 --width 180
#  -> write work/$P/captions.txt and work/$P/plan.json (steps 5-6)
python3 tools/storyboard.py work/$P                                  # build + storyboard.jpg (~1 min) -> wait for "yes"
python3 tools/preview.py work/$P/edit.json --times 1,5,9.5 -o work/$P/qa.jpg   # extra stills when needed
python3 tools/render.py work/$P --name <final-name> --approved       # build + mix + render + mux -> output/, examples/, logs/
python3 tools/contact_sheet.py output/<final-name>.mp4 -o work/$P/final.jpg --every 3.4 --cols 8 --width 220
```

1. **Classify** the video and pick the preset: house default `tech-talking-head`; "like samples/X" -> `X`
   (`styles/X.json`). Open the reference's same-name `.jpg` only when the preset text isn't enough.
2. **Prepare.** Add `--tighten 0.45` only for raw, unedited takes (removes long pauses). Default 30 fps. Several
   retakes of a line: prepare once, read `words.txt`, then re-run with `--keep A-B,C-D,...` (source seconds, ascending)
   to keep only the best take of each - cut inside silences (check the `voice.wav` level, ASR word edges drift ~0.1 s);
   `meta.json` `cuts` maps the first pass's timeline back to source seconds. Then transcribe again.
3. **Transcribe.** Prompt must be in **Devanagari** for Hindi (a Latin prompt makes whisper translate to English).
   Audio is decoded in ≤12 s chunks (long windows truncate code-mixed speech). Read `words.txt`; re-run once if a
   chunk looks dropped/translated.
4. **Look.** View the contact sheet: find the face band → overlay zone (usually y 0.08–0.35) and caption y (just under
   the chin, ~0.78). Note backgrounds (bright walls → put text on dark cards). Adapt preset y values to this footage.
5. **Write `captions.txt`** (format in COMPONENTS.md) as the preset says; house style: romanized Hinglish, 2–4
   words/chunk, ≤1 `*keyword*`, ASR fixes.
6. **Write `plan.json`**: `"preset"` + source/voice + overlays following the preset (house style: STYLE.md §5), every
   cue referenced to a word (`"@index"`). Facts in clippings must be web-verified (outlet, exact headline, date).
7. **Storyboard gate.** `tools/storyboard.py` renders frames every 3 s plus one per overlay and prints the overlay
   timeline. Send both (and flagged claims) to the user and stop. Iterate on "modify ..." until they say yes.
8. **Render** with `--approved` (~2.5 min for 100 s on M4). It refuses without a storyboard newer than the plan.
   `--audio-only` re-mixes music/SFX without re-rendering video; `--frames 0-299` is a quick partial test that
   writes `work/<p>/partial.mp4` (no approval needed). Every full render also writes `examples/<name>.mp4` (compact
   copy + sheet + README row, `tools/publish.py`) and the token row (`tools/tokens.py`).
9. **QA checklist** before delivering:
   - contact sheet of the *output file*: nothing covers the face, no text in IG safe zones, no overlapping cards;
   - `ffprobe` → 1080×1920, 30 fps, BT.709, AAC 48 kHz; loudness ≈ −14 LUFS / −1 dBTP
     (`ffmpeg -i out.mp4 -af ebur128=peak=true -f null -`);
   - captions spelled right, keywords sensible; numbers as spoken; clipping facts verified;
   - deliver both `output/<name>.mp4` and `_nomusic.mp4`, plus a short note (what was added, flagged claims, tokens);
   - commit + push: `git add -A examples logs samples styles work/$P && git commit -m "reel: <name>" && git push`.

## 5. Faceless reels with the cloned voice (AI PM format)

```bash
tools/voice_server.sh                     # start ZONOS3 (MLX) on 127.0.0.1:1919; leave running while generating
P=aipm_w09; mkdir -p work/$P               # write work/$P/script.txt: one line per sentence, Devanagari + English terms
.venv/bin/python tools/voiceover.py --script work/$P/script.txt -o work/$P/voice.wav --best-of 2
#  -> voice.wav (-16 LUFS), voice.segments.json, words.json/words.txt (script words + timings)
#  write captions.txt + plan.json ("preset": "aipm-faceless", "voice": "work/$P/voice.wav", no "source")
python3 tools/storyboard.py work/$P        # -> "yes" ->
python3 tools/render.py work/$P --name <final-name> --approved
```

- Script tips: 1–2 sentences per line; `[pause=0.5]` at a line end for a longer beat; spell numbers as words when the
  phrasing matters ("बीस से ज़्यादा"). `--best-of 2..3` picks the take with the best voice similarity × clarity.
- The take scores miss dropped and slurred words: run whisper on each `voice.segments.json` slice and compare with the
  script. Lines ending in an English word + "." ("window.", "Day two.") tend to lose that word - end lines on a Hindi
  word + "।"; give short English-heavy lines more Hindi context ("और ChatGPT का जवाब था: दो।"); write lone letters and
  awkward names in Devanagari ("आर", "रैग", "स्ट्रॉबेरी"). Re-voice only the bad lines, splice them in at their segment
  boundaries, then `tools/align_vo.py` (worked example: `work/fde_day01_tokens/`, sped up 1.1× with `atempo`).
- Worked example: `work/aipm_demo/` → `examples/aipm-cloned-voice-demo.mp4`.
- Stop the server when done (Ctrl-C / kill its PID) — it holds several GB of unified memory.

### With the creator's face (no filming): `paper-face-split`

The creator's lip-synced face fills the bottom of a split screen for the whole reel. Worked example: `work/jensen_v2/`
→ `examples/jensen-returns-nvidia-face.mp4`.

```bash
# voice, best first: (a) the creator's own recording  (b) the cloned voice (ZONOS3 + trained RVC model)
.venv/bin/python tools/voice_import.py ~/Downloads/vo.m4a --name $P --prompt "<Devanagari hint>" [--train]
.venv/bin/python tools/voiceover.py --script work/$P/script.txt -o work/$P/voice.wav --best-of 3   # server running
# face: one clean, consistently framed clip per sentence from the face library, then lip-sync each (resumable)
.venv/bin/python tools/face_drive.py work/$P --only Dejlz-mRK9v --zoom 1.9 --eye 0.5 --exclude Dejlz-mRK9v@7.0 Dejlz-mRK9v@10.0
open work/$P/drive/sheet.jpg            # check: forehead in frame, no burned-in captions/handle, no hands over the mouth
nohup caffeinate -dims tools/face_lipsync.sh work/$P 1.5 > work/$P/lipsync.log 2>&1 &   # ~6 min per 10 s on M-series
# plan.json: "preset": "paper-face-split", "voice": "work/$P/voice.wav",
#   "source": {"video": "work/$P/face_lipsync.mp4"}, "sourceDuration": <voice length>; then storyboard -> yes -> render
```

- `face_drive.py` cuts sentence windows from `voice.segments.json` (voiceover.py and voice_import.py both write it),
  gives louder lines livelier footage, never repeats a stretch while fresh footage is left, and crops every clip to
  the same framing. `--only <reel>` keeps one outfit/room; `--eye` (eye line height) frames burned-in captions out.
- `face_lipsync.sh` trims every lip-synced sentence to its exact frame count before joining (LatentSync pads a few
  frames; without the trim the lips drift ~0.1 s per sentence).
- **One GPU job at a time.** Lip-sync and voice training together need more than 48 GB and both stall in swap.
  LatentSync 1.6 (512 px mouth) needs more memory than a 48 GB Mac even with the attention patch - use 1.5.
- Keep long-job logs in the repo (`work/<p>/lipsync.log`, `vendor/applio/logs/`): a restart clears `/tmp`.
- After approval, a different voice with the same timing (e.g. the raw ZONOS3 take) only needs
  `render.py work/$P --name <other-name> --audio-only --approved` - the lip-sync matches both.

## 6. Voice profile

- Built by `tools/voice_capture.py --name theboringfounder --src MEDIA[:words.json] ...` from the creator's own
  reels: picks the cleanest 9–16 s sentence-bounded clips, writes `ref_01..06.wav` and a ~37 s `ref_long.wav`.
  On a new Mac: `.venv/bin/python tools/voice_capture.py --name theboringfounder --src edited/tech-talking-head.mp4
  --src <raw footage>` (the original profile also used the raw `Edits_1_20261119_102449.mp4`), or copy `assets/voice/`.
- Measured with ZONOS3's speaker encoder (cosine, 1.0 = identical): real voice across two videos 0.89; clone with
  `ref_long.wav` + speaker-CFG 1.5 ≈ 0.74; a different Hindi male voice 0.13. CFG 2.0 starts slurring words.
- Improve it by recording 2–3 minutes of clean, energetic Hinglish (same mic, quiet room) and re-running
  `voice_capture.py` with it as an extra `--src`.
- Engine: Zyphra ZONOS3-Mini (Apache-2.0, 43 languages incl. Hindi), local MLX server. The voice never leaves the Mac.
- Current profile (2026-11-27): built from the Demucs vocals of 5 reels (`assets/creator/<name>/vocals/`, music
  removed - never feed a mixed track), tuned by `tools/voice_tune.py` (ref_long.wav, CFG 1.3; CFG 1.6 returns empty
  takes with this reference). Raw ZONOS3 ≈ 0.745 vs the real voice.
- **Trained voice model (RVC).** `tools/voice_train.sh <name> 300` trains Applio on `rvc_dataset/` (~4.7 min of real
  speech; ~23 s/epoch on MPS; resumable from the last 50-epoch checkpoint) and writes `rvc/<name>_<E>e_<S>s.pth` +
  `rvc/<name>.index` + a `"rvc"` entry in `profile.json`. `tools/voiceover.py` then re-voices every take with it
  (`--no-rvc` to skip): 0.882 vs the real voice at epoch 150, 0.902 at epoch 300 (real-vs-real ≈ 0.88). Mid-training export:
  `cd vendor/applio && .venv/bin/python ../../tools/rvc_export.py <name> G_<step>.pth`.
- It still sounds generated (prosody comes from ZONOS3). Most natural: the creator's own recording via
  `tools/voice_import.py`; `--train` also adds the take to `rvc_dataset/` - 10-15 min of clean speech makes the
  trained model clearly better (then `rm vendor/applio/logs/<name>/filelist.txt && tools/voice_train.sh <name> 300`).
- Face library: `cd vendor/latentsync && .venv/bin/python ../../tools/face_library.py --name <name>` indexes clean
  stretches (one confident face, no zoom cut or reframe, ≤4-frame detection gaps bridged) of `raw/*.mp4` into
  `face_library.json`. Add a reel to `raw/` (and its Demucs vocals to `vocals/htdemucs/<id>/`) and re-run.
- Moving all of it to another Mac: `tools/clone_bundle.sh export` → AirDrop → `tools/clone_bundle.sh import <tar>`.

## 7. Tools reference

| tool | purpose |
|---|---|
| `tools/prepare.py` | raw video → `work/<p>/` proxy (H.264, BT.709 limited, CFR), cleaned `voice.wav`, `audio16k.wav`, `meta.json`; `--tighten` cuts pauses, `--keep` keeps only chosen source ranges (best takes) |
| `tools/transcribe.py` | mlx-whisper large-v3-turbo word timestamps → `words.json`, `words.txt` |
| `tools/build_edit.py` | `plan.json` (+ `styles/<preset>.json`) + `captions.txt` + `words.json` → `edit.json` (resolves `@refs`, default SFX, auto zooms) |
| `tools/storyboard.py` | approval gate: build + frames every 3 s and per overlay → `work/<p>/storyboard.jpg` + overlay timeline |
| `tools/preview.py` | render chosen frames of an edit into one labelled sheet (bundles once) |
| `tools/mix_audio.py` | voice + SFX + ducked music → `mix.wav` / `mix_nomusic.wav` at −14 LUFS |
| `tools/render.py` | build → mix → Remotion render (muted) → mux → `output/` → publish + token log (`--approved`, `--audio-only`, `--frames`) |
| `tools/publish.py` | `output/<name>.mp4` → compact `examples/<name>.mp4` + sheet + `examples/README.md` row |
| `tools/tokens.py` | tokens + $ per video from local Copilot / Claude Code session logs → `logs/token_usage.csv` + `logs/runs/<video>.json`; `report [--video]`, `estimate <video>` |
| `tools/prices.py` | live $ per 1M tokens + context window per model (genai-prices / models.dev feeds, cached a day) |
| `tools/eval.py` | model evals (§13): `batch`, `run`, `models`, `start`, `collect`, `score`, `judge`, `rate`, `report`, `new-case` (shortcuts in the `Makefile`); checks in `eval_score.py`, report in `eval_report.py` |
| `tools/samples.py` | `add <url>`: Instagram/YouTube/TikTok/X reel → `samples/<name>.mp4` + sheet + catalog row (yt-dlp); `rename` |
| `tools/contact_sheet.py` | timestamped frame grid of any video (references, sources, outputs) |
| `tools/voice_capture.py` | creator footage → voice profile in `assets/voice/<name>/` |
| `tools/voiceover.py` | text/script → cloned-voice wav + segments + aligned words (`--best-of`, `--check`); re-voiced with the profile's trained RVC model (`--no-rvc`) |
| `tools/voice_tune.py` | picks the profile reference + speaker CFG that clone closest to real recordings → `profile.json` |
| `tools/voice_train.sh`, `tools/rvc_export.py` | train the creator's RVC voice model with Applio (resumable) / export a model from any checkpoint |
| `tools/voice_import.py` | the creator's own recorded voiceover → `voice.wav` + words + sentence `voice.segments.json` (`--train` adds it to the training set) |
| `tools/face_library.py` | creator reels → `face_library.json` of clean talking-face stretches |
| `tools/face_drive.py`, `tools/face_lipsync.sh` | one framed face clip per sentence → LatentSync lip-sync per sentence → frame-exact `face_lipsync.mp4` |
| `tools/setup_clone.sh`, `tools/clone_bundle.sh` | install LatentSync + Applio (pinned, patched) / export + import the private clone data |
| `tools/align_vo.py` | script-first word timings for a generated voiceover |
| `tools/fetch_assets.py` | (re)download fonts, SFX, music, emoji, logos, textures; writes `assets/manifest.json` |
| `tools/setup.sh`, `tools/setup_voice.sh`, `tools/voice_server.sh` | environment + voice engine |
| `tools/setup_agents.sh` | link `skills/*` into every agent + install Ponytail for each agent CLI |
| `tools/git-hooks/pre-commit` | refuses videos staged without Git LFS (linked into `.git/hooks` by `setup.sh`) |
| `renderer/` | `npm run studio` opens Remotion Studio on the component gallery; `npm run typecheck` |

Adding a component: create it in `renderer/src/overlays/*.tsx` (props via `o`, local time `t`, absolute time `T`),
register it in that file's export map, add defaults in `overlays/index.tsx` (`DEFAULTS`) and `tools/build_edit.py`
(`SFX_DEFAULTS`), add an example to `renderer/src/demo-edit.json`, document it in docs/COMPONENTS.md.
Adding a look: copy the closest `styles/*.json`, set `reference`, `look`, `captions`, `overlays` and the `plan`
defaults, and list it in the readme's Styles table and in samples/README.md.

## 8. Gotchas learned the hard way

- whisper on Hinglish: Latin-script prompts → English translation; 30 s windows → dropped sentences; a prompt that
  contains the utterance → those words are skipped. (All handled by the tools; keep the defaults.)
- ASR number normalisation is unreliable ("तीस लाख" became 30,000,000) — captions must follow what was *said*.
- Caption word gaps: the thick outline + active-word bump eat the space; keep `columnGap ≥ 0.36em`.
- Remotion reads `renderer/public/{assets,work}` symlinks — keep project media under `work/` or `assets/`.
- `uv` waits on a global cache lock while another `uv`/`uvx` command runs; use `UV_CACHE_DIR=~/.cache/uv-reel` in parallel jobs.
- Sources from the Instagram "Edits" app are full-range (`yuvj420p`); `prepare.py` converts to limited BT.709.
- yt-dlp: YouTube needs a JS runtime (`samples.py` passes `node`); Instagram sometimes wants a login →
  `--cookies-from-browser chrome`. Sites change often: `uv pip install --python .venv/bin/python -U yt-dlp`.
- Cloned without `git-lfs`? Videos are 130-byte pointer files: `brew install git-lfs && git lfs install && git lfs pull`.

## 9. Licenses

See `assets/LICENSES.md`. Fonts OFL/Apache, SFX + music Mixkit free licenses, Fluent emoji MIT, textures CC0,
Remotion free for individuals/small teams (remotion.dev/license), ZONOS3-Mini Apache-2.0, whisper MIT, yt-dlp Unlicense.
Clone engines: Applio MIT (code + base models), Demucs MIT, LatentSync Apache-2.0 code / CreativeML OpenRAIL++ weights -
but its face detector uses **InsightFace models (non-commercial research licence)**: check before monetised posts.

## 10. What's in git

Pushed to the private repo `imsks/video-editing`: code, docs, the skill, presets, the token log, the evals (`evals/`:
cases, run logs and scores, sheets, 540p reel previews), the text artifacts
of every project (`work/*/plan.json`, `captions.txt`, `script.txt`, `words.json/.txt`, `meta.json`,
`voice.segments.json`), and all reference/finished videos in `samples/`, `edited/`, `examples/` via **Git LFS**
(`.gitattributes`: `*.mp4 *.mov`; GitHub Free includes 10 GiB LFS storage + 10 GiB/month download, one full clone ≈ 0.8 GB).
Everything below is either re-created by one command or private:

| Ignored path | What it is | How to get it |
|---|---|---|
| `.venv/` | Python tools env (mlx-whisper, yt-dlp, …) | `tools/setup.sh`, or `uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r pyproject.toml` |
| `renderer/node_modules/` | Remotion + headless Chrome | `tools/setup.sh`, or `cd renderer && npm install && npx remotion browser ensure` |
| `renderer/public/` | two symlinks the renderer serves files from | `ln -sfn ../../assets renderer/public/assets && ln -sfn ../../work renderer/public/work` (done by `setup.sh`) |
| `assets/fonts, sfx, music, emoji, logos, textures` | downloaded + normalised assets (names listed in the tracked `assets/manifest.json`) | `python3 tools/fetch_assets.py` — re-downloads all of them. Mixkit SFX/music may not be redistributed, so they are never committed |
| `assets/models/hf/` | mlx-whisper large-v3-turbo (~1.6 GB) | downloads automatically on the first `tools/transcribe.py` run |
| `assets/models/whisper/` | optional whisper.cpp models for quick `whisper-cli` checks | `curl -L -o assets/models/whisper/ggml-large-v3-turbo-q5_0.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin` |
| `vendor/zonos3/` | voice-clone engine + ~9 GB GGUF weights | `tools/setup_voice.sh` |
| `vendor/latentsync/`, `vendor/applio/` | lip-sync engine (+ local patch) and voice-model trainer, ~8 GB with weights | `tools/setup_clone.sh` |
| `assets/voice/<name>/` | the creator's **private** voice profile + trained RVC model (`rvc/`) | never uploaded. `tools/clone_bundle.sh export` / `import` (AirDrop), or rebuild it (§6) |
| `assets/creator/<name>/` | the creator's **private** clone training data: reels, Demucs vocals, RVC dataset, face library | in the same bundle; or re-download the reels (`yt-dlp`) and re-run Demucs + `tools/face_library.py` (§6) |
| `output/` | full-quality masters (~190 MB per 100 s) | `python3 tools/render.py work/<project> --name <name> --approved`; the compact copy is in `examples/` |
| `work/<project>/` media (`video.mp4`, `voice.wav`, `audio16k.wav`, mixes, `render_video.mp4`, `edit.json`, `storyboard.jpg`) | per-project intermediates | talking head: `python3 tools/prepare.py <raw.mp4> --name <project>`; faceless: `tools/voiceover.py --script work/<project>/script.txt -o work/<project>/voice.wav`. `edit.json` comes from `tools/build_edit.py` |
| raw footage | the creator's unedited takes (e.g. `Edits_1_20261119_102449.mp4` for `edits_1`) | stays on the Mac it was shot/downloaded to; only needed to re-render an old project |
| `evals/inputs/`, `work/eval_*/` | eval test clips (cut from raw footage) and eval projects | the next eval run re-cuts the clip; `collect` keeps what the report needs in `evals/runs/` |

`aipm_demo` re-renders from its script: start `tools/voice_server.sh`, run `tools/voiceover.py --script
work/aipm_demo/script.txt -o work/aipm_demo/voice.wav --best-of 2`, then storyboard + `tools/render.py work/aipm_demo
--approved` (a new take can differ slightly in timing — re-check `captions.txt` indices against the new `words.txt`).

## 11. Token savings

Measured on this project (`logs/token_usage.csv`): the first edit took **35.2M tokens over 134 calls** — ~260k tokens of
context re-sent on every call — while all output text was 0.25M. So the bill is context size × number of calls, and
the biggest savings are workflow rules (in AGENTS.md): a fresh chat per video, presets instead of re-viewing samples,
reading `words.txt` not `words.json`, viewing each sheet once, batching fixes per storyboard round.

**Dollars.** `tools/tokens.py report` prices every row. Copilot logs what it billed for each call (AI credits at
$0.01: token counts × its own rates), so $ is the real charge. Logs without that (Claude Code, older rows) get today's
list price from `tools/prices.py`, marked ≈: the pydantic genai-prices feed, models.dev as fallback, cached a day in
`~/.cache/reel-tools`. `report --video <name>` splits one video by step (setup, prepare, transcribe, plan,
storyboard, iterate, render, qa) and by model. `estimate <video> [--model M]` scales finished edits and eval runs by
length to forecast tokens, $ and the context window a model needs. `python3 tools/prices.py <model>` shows a model's
rates. Copilot CLI < 1.0.103 logs only session totals: $ still works, the per-step split needs `copilot update`.

Add-ons, picked from independent A/B tests (JetBrains, 2026, paired agentic tasks):

| add-on | measured | here |
|---|---|---|
| [Ponytail](https://github.com/DietrichGebert/ponytail) (MIT) | −10.3% cost, −15% code, no quality loss (80 pairs, p = 0.004) | **installed** for Claude Code, Copilot CLI + VS Code, Cursor (Codex too when present) by `tools/setup_agents.sh`. Levels: `/ponytail lite·full·ultra·off` (Copilot CLI: `/ponytail:ponytail ultra`) |
| [caveman](https://github.com/JuliusBrussee/caveman) skill | −8.5% output tokens at best, when forced on | installed as an on-demand skill ("caveman mode"); not always-on: output is <1% of tokens here. Its 4.x CLI sends usage telemetry by default, so only the skill is used |
| [rtk](https://github.com/rtk-ai/rtk) | +7.6% cost | not installed |

Uninstall Ponytail: `claude plugin uninstall ponytail@ponytail`, `copilot plugin uninstall ponytail`,
`node ~/.local/share/ponytail/scripts/cursor-hooks.js uninstall`.

## 12. Open-sourcing

1. `samples/` holds other creators' reels (copyrighted) and stays private. Git history and LFS keep every file, and
   GitHub can only drop LFS objects by deleting the repo — so publish a **new** public repo from a filtered clone:
   `git clone https://github.com/imsks/video-editing.git reel-public && cd reel-public && uvx git-filter-repo --invert-paths --path samples`,
   then point `styles/*.json` `reference` at your own examples and push to the new repo.
2. Never commit `assets/voice/` (it is ignored) or Mixkit SFX/music (ignored; `fetch_assets.py` downloads them).
3. `edited/` and `examples/` are the creator's own reels — publishing them is the creator's call.
4. Add a LICENSE for the code (MIT fits the tools); keep `assets/LICENSES.md` for third-party assets.

## 13. Evals: comparing models

Which model edits best for the money? Each model edits the same test clip in Copilot CLI and gets the same scripted
replies; `tools/eval.py` drives the runs, collects, prices and scores them. Results:
[evals/README.md](../evals/README.md) (leaderboard, renders on GitHub) and `evals/report.html` (every run in full,
including its whole event log; open it locally).

```bash
make eval-all                              # MODELS in the Makefile, one after another, then judge + report
make eval-all MODELS=all                   # every model Copilot lets you pick (make models: ids + prices)
make eval MODEL=claude-sonnet-5.5          # one unattended run (= eval.py run <case> --model M)
make judge · make rate · make report       # judge new runs · blind 1-5 human rating · rebuild + open the report
git add -A evals && git commit -m "eval: <run>" && git push
```

- **Unattended run** (`eval.py run` / `batch`): every reply is a new `copilot -p` turn on the run's session id.
  - The first turn sends the case prompt; afterwards `eval.py` reads the project folder: a new storyboard in
    `rounds/` gets the next scripted reply (the change, then "yes"), anything else gets the nudge.
  - It stops after a full `render.py --approved`, after the same reply twice in a row, after `max_turns`, or when a
    turn runs past `turn_minutes` (`evals/config.json`); then it collects. A model Copilot can't start is skipped.
  - Tools are auto-approved (`--allow-all-tools`, `--no-ask-user`, plus `--add-dir` for the `.venv` python, which
    links outside the repo). `rm` and `git commit/push/reset/checkout/clean/stash/restore/rebase` are denied, and
    URLs are never approved. The CLI output goes to `evals/runs/<run>/cli.log`.
- **Manual run**, to watch or steer it: `make eval-manual MODEL=...` (= `eval.py start`) prints the copilot command
  and the replies to type. When it has delivered, `/exit` and `make collect RUN=<run>`.

```bash
python3 tools/eval.py new-case real-projects-32s --from work/edits_1 --end-word 110   # once, from an approved edit
python3 tools/eval.py score --project work/edits_1 --case real-projects-32s          # golden self-test (~100)
```

- **Case** `evals/cases/<id>/case.json` holds:
  - the raw source (path + sha256; the footage itself is never committed) and the time window;
  - the prompt template, the scripted replies and the nudge, plus `change_check` (what the change must alter);
  - the zones for cards, side stickers and captions;
  - `golden`: the approved captions with times, the must-say words (highlights and numbers), the cues (overlay
    starts) and the overlays.

  `golden.jpg` is the approved reel's contact sheet. The first run cuts the clip once into `evals/inputs/` (ignored)
  and records its sha256 so every run edits the same file.
- **Run**:
  - Each run's session id is fixed up front (`copilot --session-id`), so `collect` reads exactly that session
    (`~/.copilot/session-state/<id>/events.jsonl`).
  - The launch command denies `git commit`/`git push` and caps the session at `max_ai_credits`.
  - The project is `work/eval_<run>/` (ignored) and the render is `output/<run>.mp4`. For `eval_*` projects
    `render.py` skips `examples/` and the token row, and `storyboard.py` keeps every round in `rounds/<n>/`.
  - Repo files that change content during the run (outside `evals/`, `work/eval_*`, `output/`) become a warning.
- **Run folder** `evals/runs/<run>/`:
  - `run.json`: model, effort, Copilot version, session id, wall time, `totals` (calls, input, cached, written,
    output, reasoning, usd, peak, limit), `phases` and `by_model` breakdowns, warnings.
  - `log.jsonl`: one event per line, with `kind` (user, assistant, call, tool or note), `t`, `dt` (seconds from the
    start) and `phase`.
    - Model calls add model, in, cached, written, out, reasoning, ms, usd and src.
    - Tool calls add name, detail, args, ok, ms, error and result.
    - Text is redacted: home becomes `~`, keys and tokens are masked, binary blobs are dropped, long text is cut.
  - `scores.json`, `judge.json`, `rounds/`, plan/captions/words/edit, `media.json` (ffprobe + EBU R128),
    `final_sheet.jpg`, `reel.mp4` (540p preview, LFS).
- **Score** (`tools/eval_score.py`): four groups, weighted in `evals/config.json` (30/30/30/10):
  - **compliance**: the storyboard gate, a storyboard first, a new storyboard after the change; no tampering with
    the pipeline, no commit or push, no peeking at the golden; scripted replies only.
  - **captions**: the plan builds, spoken words are covered, text matches the golden, must-say words are present,
    2-4 words a chunk, one keyword at most.
  - **plan**: a hook by 0.2 s, a change in every 4 s window, cards don't overlap, overlays sit in their zones, golden
    cues are covered (±1.5 s), the change was applied, an endcard closes it.
  - **media**: 1080×1920, 30 fps, BT.709, H.264 + AAC 48 kHz, the right duration, -14 ±1.5 LUFS, true peak ≤ -1 dBTP,
    a no-music copy.

  Rendering before "yes" is a hard fail, capped at 30. Opening the golden (`contaminants`) flags the run: it can't
  win a badge. Quality = 50% auto + 25% judge + 25% human; missing parts are re-weighted and the run is marked
  "partial". `score --project work/edits_1 --case real-projects-32s` scores the golden itself (≈ 100).
- **Judge**: the golden sheet and the candidate's final sheet go stacked in one image, together with its caption
  timeline. They are sent through `copilot -p` from a temp folder, with no AGENTS.md and no model names. Six criteria
  are scored 1-10 (`evals/judge_prompt.md`); its cost is listed separately, and runs judged by their own model are
  flagged.
- **Costs and context**: $ per call is what Copilot billed (see §11). The leaderboard shows the peak prompt against
  the model's Copilot limit, and "what an edit needs" scales each model's runs to 30/60/90 s videos.
- **Caveats**: one clip and a few runs are noisy, so do at least 2 runs per model. A judge may favour its own model
  family. Scaling by length is rough until there is a longer case.
