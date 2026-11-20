# Style samples

Reference reels for prompts like *"edit ~/Downloads/raw.mp4 like samples/<name>.mp4"*. Each video has a same-name
contact sheet (`<name>.jpg`) - open the sheet, not the video. Where a matching preset exists, `"preset": "<name>"` in
plan.json reproduces the look (`styles/<name>.json`). Add more with `python3 tools/samples.py add <url>`.
Third-party reels are private references: drop this folder before open-sourcing (docs/TECHNICAL.md "Open-sourcing").

| sample | look | preset | source | length |
|---|---|---|---|---|
| [quote-card-small-captions.mp4](quote-card-small-captions.mp4) · [sheet](quote-card-small-captions.jpg) | Small white sentence-case captions above a persistent square image card carrying the reel's core line; nothing else (formerly `centered-caption-with-image.MP4`) | `quote-card-small-captions` | [@abby.wurm](https://www.instagram.com/abby.wurm/) · Instagram | 14 s |
| [photo-row-serif-title.mp4](photo-row-serif-title.mp4) · [sheet](photo-row-serif-title.jpg) | Fixed top header: row of 3 photos + 2-line serif quote title; captions as a tiny teal pill in handwritten caps (formerly `images-top-centered-title-with-caption.MP4`) | `photo-row-serif-title` | [@diewithoutregretss](https://www.instagram.com/diewithoutregretss/) · Instagram | 59 s |
| [plain-centered-captions.mp4](plain-centered-captions.mp4) · [sheet](plain-centered-captions.jpg) | Landscape podcast clip; only small white sentence-case captions mid-frame, rare small photo inset (formerly `video-with-centered-captions.MP4`) | `plain-centered-captions` | [@garyvee](https://www.instagram.com/garyvee/) · Instagram | 130 s |
| [split-screen-explainer.mp4](split-screen-explainer.mp4) · [sheet](split-screen-explainer.jpg) | Tech explainer, 3 min: top 45% is a warm-grey paper panel (condensed Anton titles, mono tags in coloured boxes, photo prints), face in the bottom 55%; deep dives cut to full-screen paper/dark diagram scenes with a teal kicker; no captions, ends on a "?" | `split-screen-explainer` | [@ayk.ontech](https://www.instagram.com/ayk.ontech/) · [Instagram](https://www.instagram.com/reel/Df7vEwiuLd7/) | 180 s |
| [split-screen-explainer-binary.mp4](split-screen-explainer-binary.mp4) · [sheet](split-screen-explainer-binary.jpg) | Same split-screen explainer, 3 min (transistors, binary): adds a binary-digit top panel behind the face, brown kraft-paper history scenes, ruled notebook paper with handwritten maths, Anton number reveals; no captions | `split-screen-explainer` | [@ayk.ontech](https://www.instagram.com/ayk.ontech/) · [Instagram](https://www.instagram.com/reel/Df42ikRs4FZ/) | 176 s |
