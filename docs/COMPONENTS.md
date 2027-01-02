# plan.json reference

`plan.json` (agent-written) → `reel storyboard` / `reel render` (the plan compiler) → `edit.json` (renderer input). Visual catalogue of every
component: `docs/refs/component_gallery.jpg` (source: `renderer/src/demo-edit.json`).

## Time values

Any `s`, `e`, `at`, `t` (and any key ending in `At`: `hlAt`, `idsAt`, `countAt`, `badAt`, `citeAt`) may be a number
(seconds) or a **word reference** from `words.txt`:
`"@12"` = start of word 12 · `"@12e"` = end of word 12 · `"@12+0.3"` / `"@12e-0.1"` = with offset.

## Edit-level keys

| key | example | notes |
|---|---|---|
| `preset` | `"talking-head"` | fills every key the plan doesn't set from `styles/<name>.json` → `plan` (dicts like `captions` merge key by key) |
| `theme` | `"tech"` | `default` (neutral, yellow accent; studio.json `brand` restyles it), `tech`, `aipm`, `minimal`, `explainer` (teal accent), `paper` (white cards, ink text, crimson accent - for paper backdrops), `cinema` (gold accent, red danger, violet `alt`, Archivo Expanded titles - cinematic look) |
| `fps` | `30` | |
| `source` | `{"video": "work/p/video.mp4", "anchorY": 0.52}` | talking head; `anchorY` = zoom origin (eye line). Omit for faceless. Split screen: `"split": 0.45` puts the camera below that line (eye line at 42% of it) and a `"panel"` (`paper` `dark` or CSS) above it. Framed: `"frame": {"keys": [{"t": 0, "x": 0.5, "y": 0.53, "w": 880, "h": 1060, "rot": -1.5, "zoom": 1}, {"t": "@29", "y": 0.4, "w": 640, "h": 740}], "border": 14, "radius": 30, "tape": true, "eye": 0.42}` puts the camera in a photo-print card on a full-frame `panel` (default `linen`); each key eases in over `ease` (0.6 s) from its `t`, unset fields carry over; `zoom` crops tighter on the face, `eye` = eye-line height in the card |
| `background` | `"grid"` | faceless only: `grid`, `dark`, `space` (starfield + nebula drift, with film grain + vignette over the whole frame) |
| `voice` | `"work/p/voice.wav"` | voice track (from `reel start` / `reel voiceover` / `reel voice import`); faceless duration comes from it |
| `tail` | `3.0` | seconds after the source/voice ends (end card) |
| `captions` | `{"file": "captions.txt", "style": "bold-caps", "y": 0.78, "size": 74, "active": "bump"}` | styles `bold-caps`, `minimal`, `boxed`, `cine` (extended caps, soft dark halo); active `bump`, `karaoke`, `none`; optional `font` (`display` `body` `serif` `hand` or a family from `renderer/src/fonts.ts`), `upper`, `weight`, `italic`, `color`, `bg` (boxed pill colour) |
| `zooms` | `"auto"` or `[{"s":"@0","e":"@20","scale":1.1,"mode":"cut"}]` | modes `cut`, `smooth`, `push`; `zoomScale` for auto (1.1) |
| `scrim` | `[{"s":0,"e":4,"strength":0.55}]` | top dark gradient for text over bright frames |
| `progressBar` | `true` | |
| `music` | `{"name": "lofi_sweet_september", "gain_db": -12}` or `{"src": "path.mp3"}` | names = `assets/manifest.json` → music |
| `sfx` | `[{"t": "@40", "name": "ding", "gain": 0.4, "dur": 1.2}]` | extra cues; names = manifest → sfx |
| `sfxDefaults` | `false` | turn off the automatic per-overlay entrance sounds (minimal looks) |
| `overlays` | `[...]` | below |

## Overlay keys (all types)

`type`, `s`, `e` (required) · `x`, `y` (centre, 0..1; defaults per type) · `scale` · `rotate` (deg) ·
`enter` (`pop` `slide-up` `slide-down` `slide-left` `slide-right` `drop` `fade` `none`) · `exit` (`fade` `pop` `slide-up`
`slide-down` `none`) · `z` (≥100 = above captions) · `sfx` (override default entrance sound; `null` = none) · `sfxGain`.
Text fields accept `*accent*` markup (the theme's accent colour). Long titles auto-shrink to fit.

## Types

Generated from `renderer/src/overlays/catalog.json` (`reel docs`); edit the catalogue, not these tables.

<!-- catalog:start -->
| type | key props (defaults) | default y / enter / sfx |
|---|---|---|
| `hook` | `kicker`, `lines[]`, `accent[]` (line idx), `size` 88, `plate` true, `sub` | .20 / fade / whoosh |
| `title` | `text` (`\n` = new line), `size` 120, `plate` true, `font` (`display` default · `serif` `body` `hand` or a family, e.g. `"Instrument Serif"`), `upper` (default only for display), `italic`, `weight`, `color`, `maxWidth` 900, `mark` (`underline`: *keyword* keeps the text colour, accent underline · `highlight`: yellow marker sweeps behind *keyword* at `at`, colour `markColor`, height `markH` % of the line, 100 = solid box), `shadow` (false on paper) | .20 / pop / pop_whoosh |
| `chip` | `label`, `step`, `steps` (progress rail), `num`, `icon` (Lucide, when no step) | .115 / slide-down / swoosh_soft |
| `stat` | `value` ("30 LAKH", "99%", "1,00,000" count up), `label`, `sub`, `kicker`, `emoji`, `color` (accent/white/danger), `countUp` | .22 / pop / impact + riser |
| `news` | `masthead`, `date`, `place`, `section`, `headline`, `highlight` (substring), `dek`, `credit`, `body` or `bars`, `image`, `w` 860 | .24 / drop / paper_slide |
| `image` | `src` (path from repo root), `w` 680, `h`, `fit`, `frame` (rounded/polaroid/none; none = transparent PNGs work), `radius`, `border` (rounded frame width, 4), `caption`, `tape`, `credit` | .22 / pop / pop_whoosh |
| `sticker` | `name` (emoji stem), `size` 220, `anim` (float/bounce/wiggle/spin/pulse), `label`, `phase` | .25 / pop / pop |
| `logos` | `title`, `items[{name, label, at}]` (simple-icons slug or `assets/logos` stem), `tile` 150 | .235 / pop / swoosh_soft + pop per item |
| `checklist` | `title`, `items[{text, at, state: check/cross/none, emoji}]`, `w` 820 | .24 / slide-up / swoosh_soft + tick or error per item |
| `terminal` | `title`, `lines[{text, at, kind: cmd/out/ok/dim}]`, `cps` 30, `w` 880 | .235 / slide-up / swoosh_tech + typing + ding |
| `post` | `platform` (linkedin/x), `name`, `headline`, `time`, `text` (#tags, \n), `likes` (counts up), `comments` | .25 / slide-up / notify |
| `choice` | `title`, `titleEmoji`, `no{name|emoji,label}`, `yes{...}`, `at` (resolve moment) | .235 / pop / whoosh + error + ding |
| `fork` | `question`, `yes{label,emoji,at}`, `no{...}`, `yesWord`, `noWord` | .23 / pop / whoosh + pops |
| `resume` | `name`, `role`, `project`, `items[{text, mark, at}]`, `stamp{text, at}` | .25 / slide-up / paper_page + scribbles + impact |
| `week` | `title`, `emoji`, `sub`, `days[]` | .22 / pop / swoosh_soft |
| `callout` | `text`, `arrow` (down/down-left/down-right/up/left/right), `size` 72 | .30 / fade / scribble |
| `framework` | `letters` ("CIRCLES"), `active` (index), `title`, `sub` | .20 / fade / swoosh_tech |
| `pills` | `kicker`, `kickerIcon`, `title`, `items[{text, icon, at}]`, `flow` (arrows) | .45 / none / pop per item |
| `flow` | `items[{label, icon (Lucide) \| logo \| emoji, at}]`, `join` (`arrow` `plus` `none`), `tile` 128, `size` 28 (label px); one row of tiles popping on their words, the newest outlined in the accent (paper theme = line art) | .70 / fade / pop per item |
| `comment` | `text` ("LINK", typed from `at`, `cps` 8), `reply{text, at}` (accent pill), `placeholder`, `button`, `w` 780; comment-to-DM CTA | .70 / slide-up / pop_whoosh + typing + pop_message |
| `flash` | `color`, `peak` .85, `len` .22 | full screen / none / impact |
| `endcard` | `kicker`, `items[]`, `title` ("SAVE THIS."), `tagline`; use `z: 100` | full screen / none / whoosh_cinematic + impact |
| `broll` | `src`, `title`, `zoomFrom`, `zoomTo`, `darken` | full screen / fade / whoosh |
| `scene` | `bg` (`paper` warm-grey paper · `linen` flat off-white · `kraft` brown paper, history · `notebook` ruled paper · `dark` near-black blue · `binary` 0/1 columns · any CSS background), `h` (1 = full frame; `0.45` = only the split-screen panel, face stays visible); hides the camera, always drawn under the overlays that share its time. With a framed camera (`source.frame`) it swaps the page *behind* the card instead | full screen / none / swoosh_quick |
| `tag` | `text`, `color` (`dark` `teal` `light` `ice` `red` `purple`, or `plain` = no box, accent text for kickers), `size` 30, `fg`, `bg` | .30 / pop / click_ui |
| `micro` | calm line-art micro-interaction (`renderer/src/overlays/micro.tsx`, 1000×460, any dark panel): `scene` (`stack` `three` `conductor` `insulator` `spectrum` `direction` `silicon` `types` `doping` `junction` `gate` `binary` `network` `transistor` `voltage` `logic` `tasks` `babbage` `today`; argument scenes for opinion/reply reels: `live` `feed` `reach` `compare` `money` `interview` `cost` `habit` `verdict` `crowd` `paths` `count` `day` `free` `mission` `versus` `mirror` `explore` `footprints` `energy` `choose` `follow` `ways` `gap` `abroad` `fill` `reject`), `steps[{at, text}]` = word cues the scene reacts to in order (e.g. switch flips, electrons start flowing); no sound by default (add `sfx` by hand) | .66 / fade / none |

### Cinematic components (`renderer/src/overlays/cinema.tsx`, theme `cinema`)

Text markup: `*gold*` `~red~` `^violet^`. Colours by name: `gold` `red` `alt` (violet) `muted` `ok` `white` or CSS.
They animate themselves in (layer `enter` none) and drift slowly; the layer fades them out. Gallery (demo 43–82 s, any
theme works): `docs/refs/component_gallery_cinema.jpg`.

| type | key props (defaults) | default y / enter / sfx |
|---|---|---|
| `ctitle` | `text` (`\n` lines), `kicker` (violet mono), `sub` (muted mono), `size` 84, `color`, `outline` (hollow), `tracking` .05, `align`, `flat` (no metal) | .20 / none / swoosh_soft |
| `cnum` | `value` (count-up "2,00,000", "2.5×"), `scramble` (digits roll then settle - ids), `countUp`, `kicker`, `label`, `sub`, `color` gold, `outline`, `size` 230 | .45 / none / impact_deep + riser (glitch_quick when scramble) |
| `spell` | `text`, `marks[{i, at}]` (letter index lights gold), `count` (running count), `countLabel`, `kicker`, `dim` | .42 / none / click_ui per mark |
| `globe` | `mode` `planet` (city-lights night side, atmosphere, `rings[{r, tilt, yaw, speed, sats}]`) or `cloud` (`clusters` 6, `query{at, k, labels}` = query point + beams to the k nearest, labels in a column at `labelX`), `r` 300, `spin` .2, `tilt` 14, `phase`, `n`, `seed` | .45 / none / sweep_scifi + sparkle_whoosh at query |
| `tokens` | `items[{text, id, at}]` chips (keep leading spaces), `kicker`, `idsAt` (ids fade in), `count` + `countAt`, `hl` (indices) + `hlAt` (spotlight, others dim), `size` 54, `stagger` | .45 / none / click per chip, ding at hlAt |
| `chat` | `title`, `msgs[{from: user/ai, text, at, cps, badAt (red verdict + ✕), cite + citeAt (source chip)}]`, `think` .45, `w` 940, `size` 46 | .42 / fade / typing, pop_message, error |
| `window` | context-window grid: `title`, `cols` 12, `rows` 7, `cell` 56, `segs[{n, color, label, at, dur}]` fill in order, `fullLabel`, `scroll{at, rows, color, label, dur}` pushes old rows out the top in red | .46 / none / swoosh_tech + click_ui per seg, glitch at scroll |
| `bars` | `items[{label, value, text, color, at, sub}]`, `limit{value, label, at}` (dashed line; the part past it turns red hatched), `blocks` (one block per unit), `max`, `w` 900 | .48 / fade / swoosh_tech + swoosh_short per bar, error on overflow |
| `turns` | chat re-send staircase: `items[{at, label}]` (row n = n blocks), `per` 500 tokens per message, `unit`, `kicker` | .48 / fade / coins per row |
| `pages` | 3D page stack dropping in and turning: `title` (top sheet), `n` 30, `w` 420, `h` 560, `rx` 56, `rz` -36, `turn` 10, `tint` + `tintAt` | .45 / none / paper_page |
| `chunks` | clause cards flying out of the centre into a grid: `n` 12, `cols` 4, `labels`, `hl{at, idx}` | .47 / none / paper_slide + ding at hl |
| `curve` | self-drawing line chart: `pts` (0..1), `xLabels`, `yLabel`, `band{from, to, at, label}` (red region), `source`, `drawDur` 1.4 | .47 / none / swoosh_tech |
| `cend` | full-screen series outro: `kicker`, `big` ("DAY 01", hollow), `status`, `items[]`, `title` ("FOLLOW FOR *DAY 02*"), `tagline`, `emoji` | full screen / none / whoosh_cinematic |

### Custom components (`renderer/src/overlays/custom/`)

| type | key props (defaults) | default y / enter / sfx |
|---|---|---|
| `tree` | metric tree: `kicker`, `title`, `rows[{kicker, tone: north|primary|input|guard, items[{text, at}]}]` | .50 / fade / swoosh_soft |
| `hud` | long-form replay HUD: `chapter` (kicker), `title`, `grades[{label, g, at}]` (slots fill at `at`), `slots`, `w` 1140 | .075 / fade / none |
| `qcard` | interviewer question card: `text` (*phrase* = marker sweep at `markAt`), `label` ("Interviewer asks"), `tag` (pill after the mark, e.g. "THE REAL QUESTION"), `color`, `size` 42, `w` 1140 | .27 / slide-up / swoosh_soft |
| `notes` | live margin notes: `items[{text, kind: good|bad|idea|info, at}]` (each pops on its word), `title`, `size` 34, `h` 440 (box height, items stack from the top), `w` 1140 | .60 / none / pop per item |
| `grade` | letter-grade stamp: `grade` ("C+"; colour by letter), `label`, `note`, `size` 220, `w` 620 | .50 / none / impact |
| `pause` | pause-and-answer moment: `text` ("How would *you* answer?"), `kicker`, `sub`, `secs` (countdown ring) | .50 / pop / whoosh |
| `breakdown` | coach's breakdown: `kicker`, `title`, `blocks[{kicker, text | steps[{text, sub, at}], tone: info|good|bad|better, at}]`, `grade{value, at}`, `lesson{text, at}`, `w` 1140 | .50 / fade / swoosh_soft + pop per block |
| `chapter` | chapter title card: `kicker` ("CHAPTER 03"), `title` (*accent*), `sub`, `size` 96 | .45 / fade / whoosh |
| `dim` | darkens the frame under the overlays after it: `strength` 0.82, `color`, `w` (only the left w px, e.g. the camera column) | full screen / none / none |
| `funnel` | conversion funnel: `kicker`, `title`, `stages[{label, sub, at}]` (narrowing bars), `leak{idx, at, label}` (biggest drop in red), `w` 1140 | .50 / fade / swoosh_soft + pop per stage |
| `formula` | equation of chips: `kicker`, `title`, `terms[{text, op (= × + −), tone: accent|ok|danger|muted, at}]`, `sub` + `subAt`, `size` 32 | .50 / fade / swoosh_soft + pop per term |
| `report` | final report card: `kicker`, `title`, `grades[{label, g}]` revealed from `at` every `stagger` s, `overall{g, at}`, `fixes[{text, at}]`, `w` 1700 | .50 / fade / whoosh |
| `endscreen` | YouTube end screen: `kicker`, `title` (*accent*), `sub`, dashed slots for YouTube's video + subscribe elements (`videoLabel`, `subLabel`) | full screen / none / whoosh |
| `board` | drawing board for pro answers, built step by step, with an AI-illustration disclaimer: `kicker`, `title`, `w` 1140, `h` 560, `disclaimer`, `items[]` (board px, each with `at`): `cells{id, x, y, values[] | rows[][], size, stagger, hl[{i, r, at, color}]}` · `pointer{cells, label, steps[{i, at}]}` · `box{id, x, y, w, h, label, sub, tone}` · `node{id, x, y, r, label, tone}` · `arrow{from, to, label, tone, dashed}` · `text{x, y, text, size}` | .50 / fade / swoosh_soft + pop per item |
<!-- catalog:end -->

Assets: names for `sticker`/`emoji`, `sfx`, `music` are listed in `assets/manifest.json`; Lucide icon names at
lucide.dev (kebab-case); logo slugs at simpleicons.org plus `assets/logos/*.svg` (aws, linkedin, openai, twitter…).

## captions.txt

```
# i0-i1 | romanized text, *keyword* in lime   (indices from words.txt; one chunk per line)
0-3 | 30 *lakh* engineers
4-6 | is desh mein
208 | *GCP* pe
```
Equal word counts map 1:1 to ASR timings; otherwise words are spread over the span by length.
