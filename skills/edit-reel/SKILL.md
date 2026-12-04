---
name: edit-reel
description: Edits raw videos into finished Instagram reels in the creator's house style or in the style of a reference reel ("edit this like samples/<name>.mp4"), makes faceless AI PM reels voiced by the creator's locally cloned voice, and saves Instagram/YouTube/TikTok links into samples/ as style references. Uses the imsks/video-editing pipeline (default clone ~/Documents/Codebase/Personal/video-editing). Use when the user says "edit this", "edit this video/reel", "edit it like ...", shares an .mp4/.mov to edit, pastes a reel or YouTube link to save as a sample, answers a storyboard ("yes", "modify ..."), or asks for reel captions, overlays, an AI PM reel, a voiceover in their own voice, how many tokens or dollars an edit used or will need, or to start, collect or report a model eval.
---

# Edit reel

Root = the repo this skill is linked from: `cd "$(readlink -f ~/.agents/skills/edit-reel)/../.."` (default
`~/Documents/Codebase/Personal/video-editing`). Its `AGENTS.md` rules are mandatory (storyboard gate, token diet).
Read `docs/STYLE.md` + `docs/COMPONENTS.md` before writing a plan; `docs/TECHNICAL.md` only for gotchas/QA.

## "Edit <video> [like <reference>]"

```bash
P=<short_snake_name>
python3 tools/prepare.py <video> --name $P            # add --tighten 0.45 for raw, unedited takes; --keep A-B,C-D = best of retakes
.venv/bin/python tools/transcribe.py work/$P/audio16k.wav --lang hi --prompt "<Devanagari sentence + jargon>"
python3 tools/contact_sheet.py work/$P/video.mp4 -o work/$P/sheet.jpg --every 4 --cols 9 --width 180
# write work/$P/captions.txt + work/$P/plan.json
python3 tools/storyboard.py work/$P                   # -> work/$P/storyboard.jpg; STOP, wait for "yes"
python3 tools/render.py work/$P --name <kebab-name> --approved   # only after the user approved the storyboard
```

- [ ] Style: no reference = `"preset": "tech-talking-head"`; "like samples/<x>" or "like edited/<x>" = `"preset": "<x>"`
      and follow `styles/<x>.json` (look, captions, overlays recipe). Old/fuzzy names → `samples/README.md`. A
      reference without a preset → view its same-name `.jpg` sheet (never the video) and write `styles/<x>.json`.
- [ ] Read `words.txt` (Devanagari prompt; re-run once if a chunk got translated or dropped)
- [ ] View `sheet.jpg` once → face band, overlay zone, caption y (adapt the preset's y values to this face band)
- [ ] `captions.txt` as the preset says (house style: romanized Hinglish, 2–4 words, ≤1 `*keyword*`, numbers as spoken)
- [ ] `plan.json`: every cue `"@<word index>"`; house style = hook at 0 s, chip per step, a visual per named
      tool/number/choice, endcard in the tail, cards never overlap in a zone. Clippings = real, web-verified headlines.
- [ ] **Storyboard gate**: send the storyboard path + its overlay timeline + flagged claims, then stop. "yes/ok/go"
      → render. "modify …" → edit plan/captions → new storyboard → ask again.
- [ ] Render (auto-adds `examples/<name>.mp4` + a row in `logs/token_usage.csv`) → QA: contact sheet of the OUTPUT,
      `ffprobe` (1080×1920, 30 fps, BT.709), loudness ≈ −14 LUFS
- [ ] Deliver `output/<name>.mp4` + `_nomusic.mp4`, a short note (what was added, flagged claims, the tokens line),
      then `git add -A examples logs samples styles work/$P && git commit -m "reel: <name>" && git push`

## Save a reference link

```bash
python3 tools/samples.py add <url>                    # -> samples/<platform>-<handle>-<id>.mp4 + .jpg + catalog row
python3 tools/samples.py rename <auto-name> <style-first-kebab-name>   # after viewing the .jpg sheet
```
Then describe the look in its `samples/README.md` row: what the pipeline can rebuild and what art must be supplied
(3D renders, archive footage, illustrations). The preset is written at the first edit like it (AGENTS.md rule 2),
or right away when the user says they will use it soon.
Instagram wants a login → add `--cookies-from-browser chrome` (macOS asks once for Keychain access). Commit + push.

## Faceless AI PM reel with the cloned voice

```bash
tools/voice_server.sh &                               # local ZONOS3 MLX server (stop it when done)
.venv/bin/python tools/voiceover.py --script work/$P/script.txt -o work/$P/voice.wav --best-of 2
# plan.json: "preset": "aipm-faceless", "voice": "work/$P/voice.wav", no "source"; then storyboard -> yes -> render
```
voiceover.py re-voices every take with the trained voice model in `assets/voice/<name>/profile.json` ("rvc").

## Reel with the creator's face, no filming ("like the Jensen one")

```bash
# voice: their own recording is best (sounds human); else the cloned voice above
.venv/bin/python tools/voice_import.py <audio> --name $P --prompt "<Devanagari hint>" [--train]
.venv/bin/python tools/face_drive.py work/$P --only Dejlz-mRK9v --zoom 1.9 --eye 0.5 --exclude Dejlz-mRK9v@7.0 Dejlz-mRK9v@10.0
nohup caffeinate -dims tools/face_lipsync.sh work/$P 1.5 > work/$P/lipsync.log 2>&1 &   # ~6 min per 10 s, background
# plan.json: "preset": "paper-face-split", "voice": "work/$P/voice.wav",
#   "source": {"video": "work/$P/face_lipsync.mp4"}, "sourceDuration": <voice s>; storyboard -> yes -> render
```
- [ ] View `work/$P/drive/sheet.jpg` once: forehead in frame, no burned-in captions/handle, no hand over the mouth;
      fix with `--zoom/--eye/--exclude <reel>@<start>` (segments: `assets/creator/<name>/face_library.json`)
- [ ] Never run two GPU jobs at once (lip-sync, voice training, voice server): they stall in swap. Use LatentSync 1.5.
- [ ] Tell the user how to watch progress: `cat work/$P/lipsync.log` (sentences done)
- More real voice → better clone: `voice_import.py ... --train`, then
  `rm vendor/applio/logs/<name>/filelist.txt && nohup caffeinate -dims tools/voice_train.sh <name> 300 &`
- New Mac: `tools/setup.sh`, then `tools/clone_bundle.sh import <tar>`; old Mac: `tools/clone_bundle.sh export`
  (AirDrop/USB only, never a cloud drive)

## Iterating

- After approval: audio-only change (music, SFX gains) → `python3 tools/render.py work/$P --audio-only`
- Partial test render (no approval needed, writes `work/$P/partial.mp4`): `--frames 0-299`
- Tokens + $: `python3 tools/tokens.py report` (`--video <name>`: per step) · forecast for a new video:
  `python3 tools/tokens.py estimate <video> [--model M]` · component gallery: `python3 tools/preview.py demo --every 3 -o work/demo.jpg`

## Model evals (compare LLMs on the same test clip)

```bash
make eval-all [MODELS="a b" | MODELS=all]   # unattended: each model edits the clip, then judge + report (hours)
make eval MODEL=<model>                     # one unattended run · make models: ids + prices
make eval-manual MODEL=<model>              # prints the copilot command + replies for the user to type
```
- [ ] Run `make eval-all` / `make eval` in the background and report when it ends: the scores, $ per run and the
      `evals/README.md` leaderboard. `make rate` is the user's own blind rating (it asks for scores).
- [ ] Inside an eval run (`work/eval_*`): AGENTS.md rule 7 - normal flow, no commit/push, never open `evals/` or
      another project's files.

## Never

- Render before the user said yes to the current storyboard (unless they explicitly asked to skip it).
- Recreate the Instagram download watermark / IG-logo outro seen in `samples/` (Instagram adds those).
- Upload the voice profile (`assets/voice/`) anywhere, or footage anywhere except this private GitHub repo.
- Put text over the face, in IG safe zones (top ~150 px, bottom ~340 px), or contradict the creator on screen.
