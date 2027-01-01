---
name: edit-reel
description: Edits raw videos into finished vertical reels (Instagram, TikTok, Shorts) with The Boring Reel Studio - in the creator's own look from studio.json or in the style of a reference reel ("edit this like samples/<name>.mp4") - makes faceless reels voiced by the creator's locally cloned voice, reels with their lip-synced face without filming, trains that clone of their OWN voice and face, and saves Instagram/YouTube/TikTok links into samples/ as style references. Use when the user says "edit this", "edit this video/reel", "edit it like ...", shares an .mp4/.mov to edit, pastes a reel or YouTube link to save as a sample, answers a storyboard ("yes", "modify ..."), asks for captions, overlays, a faceless reel, a voiceover in their own voice, to clone their voice or face, how many tokens or dollars an edit used or will need, or to start, collect or report a model eval.
---

# Edit reel

Root = the repo this skill is linked from: `cd "$(readlink -f ~/.agents/skills/edit-reel)/../.."`. Its `AGENTS.md`
rules are mandatory (know the creator, storyboard gate, clone only the user, token diet), and so is
[agents/PROTOCOL.md](../../agents/PROTOCOL.md) (ask if inputs are missing → share the design → build only after "yes"). Read `docs/STYLE.md` +
`docs/COMPONENTS.md` before writing a plan; `docs/TECHNICAL.md` only for gotchas and QA. Every command: `./reel --help`.

## First: who is this for?

```bash
./reel profile        # creator, language, captions, brand, looks, CTA, clone names, after-render hooks
```
No `studio.json` -> ask the printed questions in ONE message, then
`./reel init --name ... --handle ... --language ... --captions "..." --accent "#..." --cta "..."`.

## "Edit <video> [like <reference>]"

```bash
P=<short_snake_name>
./reel start <video> --name $P [--tighten 0.45] [--prompt "<vocabulary in the spoken script>"]
# -> work/$P/ video + voice, words.txt, sheet.jpg (view once). Then write work/$P/captions.txt + work/$P/plan.json
./reel storyboard work/$P              # checks the plan, -> work/$P/storyboard.jpg + timeline; STOP, wait for "yes"
./reel render work/$P --name <kebab-name> --approved   # only after the user approved this storyboard
```

- [ ] Look: no reference = the profile's default look; a named look or "like samples/<x>" = `"preset": "<x>"`,
      follow `styles/<x>.json`. A reference without a preset -> view its `.jpg` sheet (never the video), write
      `styles/<x>.json`.
- [ ] Raw takes: `--tighten 0.45`; several retakes: run once, read `words.txt`, re-run with `--keep A-B,C-D`.
- [ ] Read `words.txt`. A chunk translated or dropped -> `./reel transcribe work/$P/audio16k.wav --prompt "..."` once
      (for Hindi the hint must be in Devanagari).
- [ ] View `sheet.jpg` once -> face band, overlay zone, caption y (adapt the preset's y values to it).
- [ ] `captions.txt` as the profile + look say (language/script, case, words per chunk, <=1 `*keyword*`).
- [ ] `plan.json`: every cue `"@<word index>"`; something changes every 2-4 s, a visual per named tool/number/choice,
      never two cards in the same spot, an end card with the profile's CTA. Clippings = real, web-verified headlines.
- [ ] **Storyboard gate**: send the storyboard path + overlay timeline + warnings + flagged claims, then stop.
      "yes/ok/go" -> render. "change ..." -> edit plan/captions -> new storyboard -> ask again.
- [ ] Render (its hooks log tokens / publish / commit / push as the profile says - don't repeat them) -> QA:
      `./reel sheet output/<name>.mp4 -o work/$P/final.jpg --every 3.4 --cols 8 --width 220`, `ffprobe`
      (1080x1920, 30 fps, BT.709), loudness about -14 LUFS.
- [ ] Deliver `output/<name>.mp4` + `_nomusic.mp4` and a short note (what was added, flagged claims, the tokens line).

## Save a reference link

```bash
./reel samples add <url>                                   # -> samples/<platform>-<handle>-<id>.mp4 + .jpg + catalog row
./reel samples rename <auto-name> <style-first-kebab-name>  # after viewing the .jpg sheet
```
Describe the look in its `samples/README.md` row. The preset is written at the first edit like it. Instagram wants a
login -> `--cookies-from-browser chrome`. Samples are private references: never publish them.

## Faceless reel in the creator's voice

```bash
./reel voice server &                                      # local ZONOS3 server (stop it when done)
./reel voiceover --script work/$P/script.txt -o work/$P/voice.wav --best-of 2
# plan.json: "preset": "faceless" (or the faceless look the profile lists), "voice": "work/$P/voice.wav", no "source"
```
The voiceover re-voices every take with the creator's trained voice model. Their own recording sounds best:
`./reel voice import <audio> --name $P [--train]`.

## Reel with the creator's face, no filming

```bash
./reel voice import <audio> --name $P                      # or ./reel voiceover ... (both write voice.segments.json)
./reel face drive work/$P [--only <reel>] [--zoom 1.9 --eye 0.5] [--exclude <reel>@<start>]
nohup caffeinate -dims ./reel face lipsync work/$P > work/$P/lipsync.log 2>&1 &   # ~6 min per 10 s; resumable
# plan.json: "voice": "work/$P/voice.wav", "source": {"video": "work/$P/face_lipsync.mp4"}, "sourceDuration": <voice s>
```
- [ ] View `work/$P/drive/sheet.jpg` once: forehead in frame, no burned-in captions/handle, no hand over the mouth.
- [ ] One GPU job at a time (lip-sync, voice training and the voice server stall in swap together).

## Clone the creator (their own voice and face only)

```bash
./reel clone status                                        # what exists, what is next
./reel clone init <name> --consent "<the user's own sentence>"   # ask the user to write it; never invent it
./reel clone add <name> <their videos/recordings...>       # vocals -> training set; 10-15 min of speech is best
./reel clone voice <name>                                  # reference clips for the speech engine
nohup caffeinate -dims ./reel clone train <name> --epochs 300 > work/train.log 2>&1 &   # ~2 h, resumable
./reel clone face <name>                                   # face library for lip-sync
```
Then set `"clone": {"voice": "<name>", "face": "<name>"}` in studio.json. Moving it: `./reel clone export` ->
AirDrop/USB -> `./reel clone import <tar>`.

## Iterating

- After approval, audio-only changes (music, SFX gains): `./reel render work/$P --audio-only`
- Partial test render (no approval needed, writes `work/$P/partial.mp4`): `--frames 0-299`
- Tokens + $: `./reel tokens` (`--video <name>`: per step) · forecast: `./reel estimate <video>`
- Every component in one sheet: `./reel preview demo --every 3 -o work/demo.jpg`

## Model evals (compare LLMs on the same test clip)

```bash
./reel eval batch <case> --models all      # unattended: each model edits the clip, then judge + report (hours)
./reel eval run <case> --model <model>     # one unattended run · ./reel eval models: ids + prices
./reel eval start <case> --model <model>   # prints the agent command + replies for the user to type
```
- [ ] Run them in the background and report when they end: scores, $ per run, the `evals/README.md` leaderboard.
- [ ] Inside an eval run (project with `eval.json`): normal flow, no commit/push, never open `evals/` or other projects.

## Never

- Render before the user said yes to the current storyboard (unless they explicitly asked to skip it).
- Clone, imitate or lip-sync anyone but the user (or someone whose consent `reel clone init` recorded).
- Recreate the Instagram download watermark / IG-logo outro seen in `samples/`.
- Upload voice profiles or clone data anywhere, or footage anywhere except the user's own private repo.
- Put text over the face, in the platform's safe zones (top ~150 px, bottom ~340 px), or contradict the speaker.
