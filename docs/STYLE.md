# House style — @theboringfounder reels

Rules every edit follows unless the user says otherwise. Derived from `edited/` (the creator's own finished reels),
`samples/` (reference creators, catalogued in `samples/README.md`) and the first pipeline edit
(`examples/real-world-projects.jpg`). Every reference video has a same-name `.jpg` contact sheet - open that, not the
video. Each look is also a preset (`styles/<name>.json`, `"preset": "<name>"` in plan.json).

## 1. Pick the format

"Edit it like samples/<x>" (or edited/<x>) always wins: use preset `<x>`. Otherwise:

| Content | Format | Reference · preset |
|---|---|---|
| Creator on camera, tech/career advice (default) | **Tech talking-head** | `edited/tech-talking-head.jpg`, `examples/real-world-projects.jpg` · `tech-talking-head` |
| AI PM interview / product case, no face | **AI PM faceless** (motion graphics + cloned voiceover) | `edited/aipm-faceless.jpg`, `examples/aipm-cloned-voice-demo.jpg` · `aipm-faceless` |
| Faceless tech concept / FDE series episode (or "like samples/cinematic-3d-documentary") | **Cinematic 3D documentary** (space backdrop, 3D planet / point clouds / page stacks, gold numbers, cloned voiceover) | `samples/cinematic-3d-documentary.jpg`, `examples/fde-day01-tokens-context-window.jpg` · `cinematic-3d-documentary` (§11) |
| Tech explainer: how a technology works / its history (or "like samples/split-screen-explainer") | **Split-screen explainer** (paper panel on top, face below, full-screen diagram scenes) | `samples/split-screen-explainer.jpg`, `samples/split-screen-explainer-binary.jpg` · `split-screen-explainer` |
| Explainer or offer/ad on camera (or "like samples/paper-diagram-explainer") | **Paper explainer, face in a frame** (camera in a photo-print card on paper, serif key phrases, line-art diagrams) | `samples/paper-diagram-explainer.jpg` · `paper-diagram-explainer` |
| Calm on-camera concept series, "keep it simple" (or "like samples/title-face-micro-animations") | **Calm explainer series** (title on top, face card, plain captions, line-art micro-animations below, almost no SFX) | `samples/title-face-micro-animations.jpg`, `examples/how-computers-work-day02-minimal.jpg` · `title-face-micro-animations` |
| Quote / motivational / non-tech | **Minimal** (small captions, image card or serif top title) | `samples/*.jpg` · `quote-card-small-captions`, `photo-row-serif-title`, `plain-centered-captions` |

## 2. Brand tokens (theme `tech` / `aipm`)

- Colours: lime `#C8F73E` (accent, max ~1 highlight per line), ink `#0E0E0E`, cards `rgba(16,16,16,.94)` with 1.5px
  `rgba(255,255,255,.12)` border, white text, red `#FF4D4F` only for "wrong/missing", green `#2BD576` for stamps.
- Type: **Montserrat 800–900 UPPERCASE** for captions, titles, chips; **Inter** for body/UI text; JetBrains Mono for
  code; Caveat for handwritten callouts; Playfair Display + Old Standard TT + UnifrakturMaguntia only for newspaper clippings.
- Icons: Lucide line icons in lime. Brand logos on white rounded tiles. Illustrations = Fluent 3D emoji stickers.
- Kicker style: lime dot + letter-spaced uppercase lime text above a title (`• NO COURSE · NO BOOTCAMP`).

## 3. Layout (1080×1920)

- Instagram UI safe zones: nothing important in the top ~150 px, bottom ~340 px, or the right ~130 px of the lower half.
- Make a contact sheet first and find the **face band**. Overlay zone = empty area above the head (for a typical desk
  shot: y 8–35%). Captions sit just under the chin (y ≈ 0.76–0.80). Never cover eyes/mouth.
- One card at a time in the overlay zone (cards ≤ ~560 px tall; use `scale` 0.8–0.92). Stickers may sit beside the head.
- Consecutive cards in the same zone must not overlap by more than ~0.2 s (end the previous card at the next one's start).

## 4. Captions

- Romanized Hinglish (never Devanagari on screen); English words spelled normally (resume, deploy, Vercel).
- ALL CAPS Montserrat 900, white, thick black outline; 2–4 words per chunk, split at natural phrase boundaries.
- ≤ 1 lime keyword per chunk (the noun/number/tool/verb that carries meaning; compound terms like `*real world*` ok).
- Fix ASR with judgment: numbers as spoken ("30 lakh", not 30,000,000), product names (Vercel, Peerlist, GCP),
  mis-heard function words (यूगि तुमको को → "kyunki tumko koi"). Never change the creator's meaning.

## 5. Overlay grammar ("minimal but engaging")

- Something changes every 2–4 s (card, sticker, zoom cut, highlighted keyword). Give ~2–3 s of captions-only breathing room every ~15 s.
- Hook (0–3 s): one strong visual on the first claim (stat card with count-up, or title card). Visible within 0.2 s.
- Problem → **real** newspaper clipping when a claim about the world is made. Promise ("in 5 steps") → hook title card.
- Steps → `chip` "0N LABEL" with N/total progress rail for ~2–3 s at each section start, then the step's visual.
- Visualise nouns, not sentences: tools → `logos` popping on the spoken word; numbers → `stat`; choices → `choice`;
  decisions → `fork`; how-to → `terminal` / `post` / `resume` mock UIs; people/feelings → emoji `sticker`; lists → `checklist`.
- Cue every pop to the word that names it (`"at": "@<word index>"`).
- End: full-screen dark recap `endcard` ("SAVE THIS." + numbered recap + lime tagline) in a 3 s tail after speech.

## 6. Motion & camera

- Entrances: spring pop (cards), slide-down (chips), drop (clippings), fade (titles); exits 0.22 s fade.
- Punch-in zoom cuts 1.0 ↔ 1.1 at sentence boundaries (≥ 2.2 s apart) anchored near the eyes (`zooms: "auto"`).
- Thin lime progress bar at the very top (`progressBar: true`).

## 7. Sound

- Every overlay entrance gets a quiet SFX (defaults in `tools/build_edit.py`): whoosh/pop/paper/impact; ticks for
  checklists, typing for terminals, ding = good, error = wrong/missing. Gains 0.3–0.6 under the voice.
- Final mix −14 LUFS, −1 dBTP. Music bed (lo-fi/tech) at `gain_db: -12`, side-chain ducked; always also export
  `*_nomusic.mp4` (for adding trending audio in Instagram).

## 8. Truth, rights, taste

- Newspaper clippings must be real: verify outlet + exact headline + date via web search; quote only the headline and
  the outlet's own one-line description; add the credit line. Don't let a clipping contradict the creator on screen —
  if a spoken stat looks wrong, keep the caption verbatim and flag it in the delivery note.
- Example data in mock UIs (users, likes) is illustrative; keep it plausible and generic ("You", "YOUR NAME").
- Only assets listed in `assets/LICENSES.md`. Brand logos: nominative use only.
- **Do not recreate the moving Instagram-logo watermark or IG-logo outro** seen in every sample — Instagram adds those
  when a reel is downloaded; they are not part of the edit.

## 9. AI PM faceless format

- `background: "grid"`, theme `aipm`, no source video; voice = cloned voiceover (`tools/voiceover.py --best-of 2`).
- Script in Devanagari with English terms in Latin script, 1–2 sentences per line, 15–75 s total.
- Screens: `hook` (kicker "AI PM INTERVIEW · WEEK NN", 2–3 heavy lines, plate false) → `framework` (CIRCLES/RICE…
  active letter) + `pills` per step → summary pills (`flow: true`) → CTA ("Save this for your next PM interview").
- Captions: bold-caps size ~62 at y 0.82.

## 10. Minimal looks (presets from samples)

- `theme: "minimal"` (white accent), no zooms / progress bar / default SFX (`"sfxDefaults": false`) / end card, no
  music unless asked. Captions in sentence case, no keywords.
- The recipe (positions, sizes, fonts, overlay list) is in each `styles/<name>.json`; positions come from the sample's
  face band, so move them to fit the new footage (never cover the face).
- Photos/images: the creator's own stills, user-supplied images, CC0 (`assets/textures`) or brand logos — never random
  web photos.

## 11. Cinematic 3D documentary (faceless)

Preset `cinematic-3d-documentary` (`styles/cinematic-3d-documentary.json`), components in
`renderer/src/overlays/cinema.tsx`. Worked example: `work/fde_day01_tokens/` → `examples/fde-day01-tokens-context-window.jpg`.

- Theme `cinema`: near-black space (`background: "space"`, film grain + vignette over everything), gold `#F4C45F`
  metallic numbers and keywords, red `#FF3B30` for failures/limits, violet `#9D8CFF` mono kickers and dates.
  Titles in **Archivo Expanded** 800–900 caps with tracking; kickers/sources in JetBrains Mono. Markup: `*gold*`
  `~red~` `^violet^`.
- Layout: title band (`ctitle` / `cnum` kicker + line) at y .13–.22, one hero visual at y .40–.55, captions (`cine`)
  at y .80. Never two heroes at once; the title band changes with each step ("STEP 1 · CHUNKING").
- Grammar: hook = a real moment (chat with a red verdict, letters lighting up, a scrambled id resolving); chapter
  cards = kicker + big title (hollow `outline` for "DAY 01") over the `globe` planet; numbers = `cnum` count-up (red
  for costs/failures); claims about the world = a verified `news` clipping, then the number as a "claims up to" `cnum`;
  concepts = data graphics (`tokens`, `window`, `bars` with `limit`, `turns`, `chunks`, `globe` cloud + `query`, `tree`,
  `curve`); end = `cend` (series kicker, hollow DAY NN, recap, "FOLLOW FOR *DAY NN+1*").
- Everything drifts slowly (each component pushes in ~3–5 % over its life); flashes only on chapter starts.
- Sound: whoosh_cinematic on chapter cards, impact_deep on reveals, riser into the interview question, music
  `curiosity` at −13 dB.
