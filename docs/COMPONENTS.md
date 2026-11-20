# plan.json reference

`plan.json` (agent-written) → `tools/build_edit.py` → `edit.json` (renderer input). Visual catalogue of every
component: `docs/refs/component_gallery.jpg` (source: `renderer/src/demo-edit.json`).

## Time values

Any `s`, `e`, `at`, `t` may be a number (seconds) or a **word reference** from `words.txt`:
`"@12"` = start of word 12 · `"@12e"` = end of word 12 · `"@12+0.3"` / `"@12e-0.1"` = with offset.

## Edit-level keys

| key | example | notes |
|---|---|---|
| `preset` | `"photo-row-serif-title"` | fills every key the plan doesn't set from `styles/<name>.json` → `plan` (dicts like `captions` merge key by key) |
| `theme` | `"tech"` | `tech`, `aipm`, `minimal`, `explainer` (teal accent) |
| `fps` | `30` | |
| `source` | `{"video": "work/p/video.mp4", "anchorY": 0.52}` | talking head; `anchorY` = zoom origin (eye line). Omit for faceless. Split screen: `"split": 0.45` puts the camera below that line (eye line at 42% of it) and a `"panel"` (`paper` `dark` or CSS) above it |
| `background` | `"grid"` | faceless only: `grid`, `dark` |
| `voice` | `"work/p/voice.wav"` | voice track (from prepare.py or voiceover.py); faceless duration comes from it |
| `tail` | `3.0` | seconds after the source/voice ends (end card) |
| `captions` | `{"file": "captions.txt", "style": "bold-caps", "y": 0.78, "size": 74, "active": "bump"}` | styles `bold-caps`, `minimal`, `boxed`; active `bump`, `karaoke`, `none`; optional `font` (`display` `body` `serif` `hand` or a family from `renderer/src/fonts.ts`), `upper`, `weight`, `color`, `bg` (boxed pill colour) |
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
Text fields accept `*accent*` markup (lime). Long titles auto-shrink to fit.

## Types

| type | key props (defaults) | default y / enter / sfx |
|---|---|---|
| `hook` | `kicker`, `lines[]`, `accent[]` (line idx), `size` 88, `plate` true, `sub` | .20 / fade / whoosh |
| `title` | `text` (`\n` = new line), `size` 120, `plate` true, `font` (`display` default · `serif` `body` `hand` or a family, e.g. `"Instrument Serif"`), `upper` (default only for display), `weight`, `color`, `maxWidth` 900, `mark` (`underline`: *keyword* keeps the text colour, accent underline), `shadow` (false on paper) | .20 / pop / pop_whoosh |
| `chip` | `label`, `step`, `steps` (progress rail), `num`, `icon` (Lucide, when no step) | .115 / slide-down / swoosh_soft |
| `stat` | `value` ("30 LAKH", "99%", "1,00,000" count up), `label`, `sub`, `kicker`, `emoji`, `color` (accent/white/danger), `countUp` | .22 / pop / impact + riser |
| `news` | `masthead`, `date`, `place`, `section`, `headline`, `highlight` (substring), `dek`, `credit`, `body` or `bars`, `image`, `w` 860 | .24 / drop / paper_slide |
| `image` | `src` (path from repo root), `w` 680, `h`, `fit`, `frame` (rounded/polaroid/none; none = transparent PNGs work), `radius`, `border` (rounded frame width, 4), `caption`, `tape`, `credit` | .22 / pop / pop_whoosh |
| `sticker` | `name` (emoji stem), `size` 220, `anim` (float/bounce/wiggle/spin/pulse), `label`, `phase` | .25 / pop / pop |
| `logos` | `title`, `items[{name, label, at}]` (simple-icons slug or `assets/logos` stem), `tile` 150 | .235 / pop / swoosh + pop per item |
| `checklist` | `title`, `items[{text, at, state: check/cross/none, emoji}]`, `w` 820 | .24 / slide-up / tick or error per item |
| `terminal` | `title`, `lines[{text, at, kind: cmd/out/ok/dim}]`, `cps` 30, `w` 880 | .235 / slide-up / typing + ding |
| `post` | `platform` (linkedin/x), `name`, `headline`, `time`, `text` (#tags, \n), `likes` (counts up), `comments` | .25 / slide-up / notify |
| `choice` | `title`, `titleEmoji`, `no{name|emoji,label}`, `yes{...}`, `at` (resolve moment) | .235 / pop / whoosh + error + ding |
| `fork` | `question`, `yes{label,emoji,at}`, `no{...}`, `yesWord`, `noWord` | .23 / pop / whoosh + pops |
| `resume` | `name`, `role`, `project`, `items[{text, mark, at}]`, `stamp{text, at}` | .25 / slide-up / paper + scribbles + impact |
| `week` | `title`, `emoji`, `sub`, `days[]` | .22 / pop / swoosh_soft |
| `callout` | `text`, `arrow` (down/down-left/down-right/up/left/right), `size` 72 | .30 / fade / scribble |
| `framework` | `letters` ("CIRCLES"), `active` (index), `title`, `sub` | .20 / fade / swoosh_tech |
| `pills` | `kicker`, `kickerIcon`, `title`, `items[{text, icon, at}]`, `flow` (arrows) | .45 / none / pop per item |
| `flash` | `color`, `peak` .85, `len` .22 | full screen / impact |
| `endcard` | `kicker`, `items[]`, `title` ("SAVE THIS."), `tagline`; use `z: 100` | full screen / whoosh + impact |
| `broll` | `src`, `title`, `zoomFrom`, `zoomTo`, `darken` | full screen / whoosh |
| `scene` | `bg` (`paper` warm-grey paper · `kraft` brown paper, history · `notebook` ruled paper · `dark` near-black blue · `binary` 0/1 columns · any CSS background), `h` (1 = full frame; `0.45` = only the split-screen panel, face stays visible); hides the camera, always drawn under the overlays that share its time | full screen / none (hard cut) / swoosh_quick |
| `tag` | `text`, `color` (`dark` `teal` `light` `ice` `red` `purple`, or `plain` = no box, accent text for kickers), `size` 30, `fg`, `bg` | .30 / pop / click_ui |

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
