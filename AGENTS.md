# AGENTS.md - Reel Editing Studio

Agent-operated pipeline: raw video (or a script) -> finished Instagram reel. The user's prompts are listed in
[readme.md](readme.md#things-you-can-say); the step-by-step flow is the `edit-reel` skill ([skills/edit-reel/SKILL.md](skills/edit-reel/SKILL.md)).
House style: [docs/STYLE.md](docs/STYLE.md) · plan/caption format: [docs/COMPONENTS.md](docs/COMPONENTS.md).

## Rules (mandatory)

1. **Storyboard first, render only after "yes".** Once `captions.txt` + `plan.json` exist, run
   `python3 tools/storyboard.py work/<p>` (frames every 3 s + one per overlay, about a minute, opens in Preview).
   Reply with the storyboard path, the overlay timeline it prints and any flagged claims, then STOP. Only an explicit
   approval ("yes", "ok", "go", "approved", "render it") allows `python3 tools/render.py work/<p> --name <name> --approved`.
   A change request -> edit plan/captions -> new storyboard -> ask again. `render.py` refuses full renders without a
   storyboard newer than the plan; never touch files to get around it. Skip the gate only when the user says so.
2. **Style by reference.** "Edit it like samples/<x>.mp4" (or edited/<x>.mp4) -> `"preset": "<x>"` in plan.json and
   follow `styles/<x>.json` (look, captions, overlay recipe); adapt its y positions to this video's face band. Old or
   fuzzy names -> [samples/README.md](samples/README.md). No preset -> view the same-name `.jpg` sheet (never decode the
   video) and add `styles/<x>.json`. No reference -> `tech-talking-head`.
3. **A pasted Instagram/YouTube/TikTok link = a new sample**: `python3 tools/samples.py add <url>`, view the `.jpg`,
   `python3 tools/samples.py rename <auto> <style-first-kebab-name>`, write its "look" in samples/README.md (incl. any art it needs; landscape references still edit to vertical).
4. **Deliver**: render (it also writes `examples/<name>.mp4` + a `logs/token_usage.csv` row) -> QA ([docs/TECHNICAL.md](docs/TECHNICAL.md) §4 step 9)
   -> short note incl. the printed tokens line -> commit + push:
   `git add -A examples logs samples styles work/<p> && git commit -m "reel: <name>" && git push`.
5. **Names**: `work/<snake_case>/`; media in `output/`, `examples/`, `samples/`, `edited/` are kebab-case `.mp4`, each
   with a same-name `.jpg` contact sheet. Videos are Git LFS (`.gitattributes`); `output/` masters stay untracked.
6. **Docs**: `readme.md` is for everyone, technical or not - plain words, the prompts, the styles, setup. Commands,
   flags, file formats and internals go in [docs/TECHNICAL.md](docs/TECHNICAL.md). A new style gets a row in both
   (readme "Styles", TECHNICAL §1 looks table) and in samples/README.md.
7. **Eval runs** (project `work/eval_*`, the prompt says "eval run"): rules 1-3 as usual, then stop after the QA note -
   render.py makes no `examples/` copy or token row, and you never commit or push. Never open `evals/` or another
   project's `work/` files: they hold the answer. `tools/eval.py` then collects the run (`make eval-all` does it all),
   and the user commits `evals/` (`git add -A evals && git commit -m "eval: <run>" && git push`); docs/TECHNICAL.md §13.

## Token diet

The first edit cost 35M tokens: about 260k tokens of context re-sent on each of 134 model calls. Context size x number
of calls is the bill; output text is <1% of it.
- **One video per chat.** Start a fresh session for each new video; don't build tools and edit in the same session.
- Read `words.txt`, never `words.json` / `edit.json` (huge). Don't re-read docs already in context.
- Images stay in context for every later call: view the source sheet once, each storyboard once, the final sheet once.
  Presets replace re-viewing samples. Use small sheets (`--width 180`).
- Batch independent tool calls; fix several storyboard notes per iteration, not one per round trip.
- Delegate web verification of a clipping to a subagent (small, separate context).
- `python3 tools/tokens.py report` shows tokens and $ per video (`--video <name>`: per step); `tokens.py estimate
  <video>` forecasts what a new one needs.

Ponytail (installed for every agent by `tools/setup_agents.sh`) applies to code in `tools/` and `renderer/`. It does
not thin out plans: overlay density follows docs/STYLE.md.

## Never

- Upload the voice profile (`assets/voice/`) or clone data (`assets/creator/`, clone bundles) anywhere, or footage
  anywhere except this private GitHub repo. Moving them between Macs: `tools/clone_bundle.sh` + AirDrop/USB only.
- Recreate the Instagram watermark / IG-logo outro seen in samples; put text over the face or in IG safe zones.
- Commit `output/` masters, raw footage, `assets/*` (licences), models, `.venv`, `vendor/`.
