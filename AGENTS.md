# AGENTS.md - The Boring Reel Studio

Agent-operated pipeline: a raw video (or a script) -> a finished vertical reel. The flow is the `edit-reel` skill
([skills/edit-reel/SKILL.md](skills/edit-reel/SKILL.md)) · editing style: [docs/STYLE.md](docs/STYLE.md) · plan and
caption format: [docs/COMPONENTS.md](docs/COMPONENTS.md) · every command: `./reel --help`.

Beyond reels: long-form 16:9 ([skills/edit-longform](skills/edit-longform/SKILL.md)), graded interview episodes
([skills/interview-breakdown](skills/interview-breakdown/SKILL.md)), Shorts from long-form, packaging, viral research,
channel review and publishing (`skills/*`), run by the role specs in [agents/](agents/README.md) and the dashboard
(`./reel dashboard`). **Every skill and agent follows [agents/PROTOCOL.md](agents/PROTOCOL.md): ask if inputs are
missing (once, with defaults) → share the final design → build only after approval → verify → report.**

## Rules (mandatory)

1. **Know the creator.** Run `./reel profile` once per chat: who, spoken language, how captions read, brand, looks,
   CTA, clone names, after-render hooks. No `studio.json` yet -> ask the questions it prints in ONE message, then
   `./reel init ...` with the answers.
2. **Storyboard first, render only after "yes".** Once `captions.txt` + `plan.json` exist, run
   `./reel storyboard work/<p>`. Reply with the storyboard path, the overlay timeline it prints, its warnings and any
   flagged claims, then STOP. Only an explicit approval ("yes", "ok", "go", "approved", "render it") allows
   `./reel render work/<p> --name <name> --approved`. A change request -> edit plan/captions -> new storyboard -> ask
   again. Never touch files to get around the gate. Skip it only when the user says so.
3. **Looks.** No reference -> the profile's default look. A named look or "like samples/<x>" -> `"preset": "<x>"`
   in plan.json and follow `styles/<x>.json`, adapting its y positions to this video's face band. A reference without
   a preset -> view its same-name `.jpg` sheet (never decode the video) and write `styles/<x>.json` (with `use_when`).
4. **A pasted Instagram/YouTube/TikTok/X link = a new sample**: `./reel samples add <url>`, view the `.jpg`,
   `./reel samples rename <auto> <style-first-kebab-name>`, describe its look in samples/README.md.
5. **Deliver.** `reel render --approved` runs the profile's `after_render` hooks (token log, examples/ copy, commit,
   push - whichever are listed); never repeat them by hand. Then QA (docs/TECHNICAL.md "QA") and a short note: what
   was added, flagged claims, the tokens line, and for a cloned voice or face a reminder to turn on the AI label.
6. **Names**: `work/<snake_case>/`; videos in `output/`, `examples/`, `samples/`, `edited/` are kebab-case `.mp4`
   with a same-name `.jpg` contact sheet. Videos go through Git LFS; `output/` is never committed.
7. **Clone only the user** (or someone whose consent `reel clone init` recorded). Refuse to clone, imitate or
   lip-sync anyone else, public figures included ([docs/RESPONSIBLE_USE.md](docs/RESPONSIBLE_USE.md)).
8. **Docs**: readme.md is for everyone (plain words, prompts, setup); commands and internals go in
   docs/TECHNICAL.md. The overlay tables in docs/COMPONENTS.md are generated: `./reel docs`.
9. **Eval runs** (the project has `eval.json`): rules 2-4 as usual, then stop after the QA note. No hooks run; never
   commit or push; never open `evals/` or another project's `work/` files (they hold the answer).

## Token diet

The bill is context size x number of calls (the first edit re-sent ~260k tokens on each of 134 calls).
- One video per chat. `./reel start` does prepare + transcribe + contact sheet in one call.
- Read `words.txt`, never `words.json` or `edit.json`. Don't re-read docs already in context.
- View each sheet once (source, each storyboard, final); keep sheets small (`--width 180`).
- Fix several storyboard notes per round. Delegate web checks of a news clipping to a subagent.
- `./reel tokens` shows tokens and $ per video; `./reel estimate <video>` forecasts a new one.

Ponytail (installed by `scripts/setup_agents.sh`) applies to code in `reelstudio/` and `renderer/`, not to plans:
overlay density follows docs/STYLE.md.

## Never

- Upload `assets/voice/`, `assets/creator/` or clone bundles anywhere, or footage anywhere but the user's own private
  repo. Move a clone with `./reel clone export` + AirDrop/USB only.
- Recreate the Instagram watermark or IG-logo outro seen in samples; put text over the face or in the platform's
  safe zones.
- Commit `output/`, raw footage, `assets/sfx|music|models|voice|creator`, `.venv`, `vendor/`, or other people's
  reels outside `samples/`.
