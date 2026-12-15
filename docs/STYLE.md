# Editing style

Rules every edit follows unless the user says otherwise. **Who** the reel is for (spoken language, how captions read,
brand, call to action) comes from `studio.json` (`./reel profile`). **Which look** comes from `styles/<name>.json`
(`"preset": "<name>"` in plan.json). This guide is the craft in between.

## 1. Pick the look

- The user names a look, or says "edit it like samples/<x>" -> preset `<x>`.
- Otherwise the profile's default look (`talking-head` in a new studio); no footage, just a script -> `faceless`.
- `./reel profile` lists every look with one line on when to use it. Each has a reference reel with a same-name
  `.jpg` contact sheet: view the sheet, never the video.

## 2. Brand

- Theme and colours come from the profile's `brand`: a renderer `theme` plus token overrides (`accent`, `accentInk`,
  `display`, `body`, ...) that restyle that theme. Looks with their own palette (cinema, paper, minimal) keep it.
- One accent colour, at most ~1 highlight per line; red only for "wrong/missing", green for stamps; cards dark and
  quiet, white text.
- Type: **display** (heavy caps) for captions, titles and chips; **body** for UI text; mono for code; hand for
  callouts; serif for newspaper clippings.
- Icons: line icons in the accent. Brand logos on white rounded tiles. Illustrations = Fluent 3D emoji stickers.

## 3. Layout (1080x1920)

- Platform safe zones: nothing important in the top ~150 px, the bottom ~340 px, or the right ~130 px of the lower half.
- Find the **face band** on the contact sheet. Overlay zone = the empty area above the head (desk shot: y 8-35%).
  Captions sit just under the chin (y 0.76-0.80). Never cover eyes or mouth.
- One card at a time in the overlay zone (cards <= ~560 px tall). Stickers may sit beside the head. Consecutive cards
  in the same zone overlap by at most ~0.2 s.

## 4. Captions

- Language and script as the profile's `captions.script` says; English words spelled normally (resume, deploy).
- Default `bold-caps`: ALL CAPS, heavy, white with a thick outline; 2-4 words per chunk, split at phrase boundaries.
- At most one accent `*keyword*` per chunk: the noun, number, tool or verb that carries the meaning.
- Fix ASR with judgment: numbers as spoken ("30 lakh", not 30,000,000), product names, misheard small words. Never
  change the speaker's meaning.

## 5. Overlays ("minimal but engaging")

- Something changes every 2-4 s (card, sticker, zoom cut, keyword); ~2-3 s of captions-only breathing room every ~15 s.
- Hook (0-3 s): one strong visual on the first claim, visible within 0.2 s.
- A claim about the world -> a **real** newspaper clipping. Steps -> a `chip` "0N LABEL" with a progress rail.
- Visualise nouns, not sentences: tools -> `logos` on the spoken word; numbers -> `stat`; choices -> `choice`;
  decisions -> `fork`; how-to -> `terminal` / `post` mock UIs; feelings -> emoji `sticker`; lists -> `checklist`.
- Cue every pop to the word that names it (`"at": "@<word index>"`).
- End: a full-screen recap `endcard` with the profile's CTA in a 3 s tail after the speech.

## 6. Motion and sound

- Spring pop for cards, slide-down for chips, drop for clippings, fade for titles; 0.22 s fade out.
- Punch-in zoom cuts 1.0 <-> 1.1 at sentence ends (`"zooms": "auto"`), a thin progress bar at the top.
- Every overlay entrance gets a quiet sound (defaults in `renderer/src/overlays/catalog.json`), gains 0.3-0.6 under
  the voice. Music bed at -12 dB, ducked under speech; final mix -14 LUFS, -1 dBTP; always a `_nomusic` copy too.

## 7. Faceless

- No source video: `"background": "grid"` (or `dark`, `space`), `"voice"` = the voiceover, which sets the length.
- Script in the spoken language, 1-2 sentences per line, 15-75 s.
- One screen at a time: `hook` (kicker + 2-3 heavy lines) -> a `framework` with the active step lit + `pills` per
  step -> summary pills -> the CTA. Captions smaller and lower (size ~62, y 0.82).

## 8. Truth, rights, taste

- Newspaper clippings must be real: verify outlet, exact headline and date by web search; quote only the headline
  and the outlet's own one-line description; add the credit. If a spoken stat looks wrong, keep the caption verbatim
  and flag it in the delivery note.
- Mock UI data (users, likes) is illustrative: plausible and generic ("You", "YOUR NAME").
- Only assets listed in `assets/LICENSES.md`; brand logos for nominative use only; photos from the creator, the user,
  CC0 textures or logos - never random web images.
- A cloned voice or face only of the creator, with recorded consent; remind them to turn on the platform's AI label
  ([RESPONSIBLE_USE.md](RESPONSIBLE_USE.md)).
- Never recreate the moving Instagram watermark or IG-logo outro seen in downloaded samples.
