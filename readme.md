# Reel Editing Studio (agent-operated)

Turns a raw vertical video (or just a script) into a finished Instagram reel in the creator's house style:
Hinglish captions, synced overlays (newspaper clippings, logos, stats, mock UIs, emoji illustrations), punch-in
zooms, sound design, music bed, and an end card — plus **automated voiceover in the creator's cloned voice** for
faceless reels. Everything runs locally on Apple Silicon.

> **Next agent:** when the user says *"edit this <video>"*, follow [§3 Talking-head workflow](#3-talking-head-workflow).
> Style decisions come from [docs/STYLE.md](docs/STYLE.md) (no rules will be given by the user). Component props are
> in [docs/COMPONENTS.md](docs/COMPONENTS.md). A worked example lives in `work/edits_1/` (plan.json + captions.txt).

## 1. Folder map

```
readme.md            this file - the process
docs/STYLE.md        house style rules (format choice, layout, captions, overlays, sound, ethics)
docs/COMPONENTS.md   plan.json / captions.txt reference for every overlay type
docs/refs/*.jpg      contact sheets: creator references, samples, component gallery, finished edits
edited/  samples/    reference videos from the creator (edited/ = own reels, samples/ = other creators)
assets/              fonts, sfx, music, emoji, logos, textures, whisper models, voice profile (see LICENSES.md, manifest.json)
assets/voice/theboringfounder/   cloned-voice references (private; never upload anywhere)
tools/               python + shell pipeline (below)
renderer/            Remotion (React) renderer: src/overlays/* components, src/Captions.tsx, src/Reel.tsx
vendor/zonos3/       local voice-clone TTS engine (ZONOS3-Mini, Apache-2.0) - created by tools/setup_voice.sh
work/<project>/      per-video working folder (proxy, transcript, plan, edit.json, mixes) - scratch
output/              final renders: <name>.mp4 (+ <name>_nomusic.mp4)
```

## 2. One-time setup (already done on this Mac)

```bash
git clone https://github.com/imsks/video-editing.git && cd video-editing
tools/setup.sh                 # add --no-voice to skip the ~10 GB voice-clone engine
python3 tools/preview.py demo --every 3 -o work/demo.jpg     # smoke test: component gallery stills
```

`tools/setup.sh` installs everything: Python tools venv (`.venv`, mlx-whisper), renderer deps (`renderer/node_modules`
+ headless Chrome), all assets (`tools/fetch_assets.py`), and the voice engine (`tools/setup_voice.sh`, ~10 GB).
Needs Homebrew `ffmpeg` and `uv`. This ffmpeg build has **no drawtext/subtitles filters** — all text is rendered by Remotion.
Git only holds code, docs and small text artifacts — see [§9](#9-whats-not-in-git-and-how-to-get-it) for everything else.

## 3. Talking-head workflow

```bash
cd ~/Documents/Codebase/Personal/video-editing
P=my_reel                                            # short snake_case project name
python3 tools/prepare.py ~/Downloads/raw.mp4 --name $P            # proxy video.mp4, voice.wav, audio16k.wav, meta.json
.venv/bin/python tools/transcribe.py work/$P/audio16k.wav --lang hi --prompt "<Devanagari sentence + jargon>"
python3 tools/contact_sheet.py work/$P/video.mp4 -o work/$P/sheet.jpg --every 4 --cols 9 --width 180
#  -> write work/$P/captions.txt and work/$P/plan.json (steps 5-6)
python3 tools/build_edit.py work/$P                                  # -> edit.json (fails loudly on bad refs)
python3 tools/preview.py work/$P/edit.json --times 1,5,9.5 -o work/$P/qa.jpg   # stills, ~30 s, no full render
python3 tools/render.py work/$P --name <final_name>                  # build + mix + render + mux -> output/
python3 tools/contact_sheet.py output/<final_name>.mp4 -o work/$P/final.jpg --every 3.4 --cols 8 --width 220
```

1. **Classify** the video (tech talking-head / AI PM / minimal) and open the matching `docs/refs/*.jpg`.
2. **Prepare.** Add `--tighten 0.45` only for raw, unedited takes (removes long pauses). Default 30 fps.
3. **Transcribe.** Prompt must be in **Devanagari** for Hindi (a Latin prompt makes whisper translate to English).
   Audio is decoded in ≤12 s chunks (long windows truncate code-mixed speech). Read `words.txt`; re-run once if a
   chunk looks dropped/translated.
4. **Look.** View the contact sheet: find the face band → overlay zone (usually y 0.08–0.35) and caption y (just under
   the chin, ~0.78). Note backgrounds (bright walls → put text on dark cards).
5. **Write `captions.txt`** (format in COMPONENTS.md): romanized Hinglish, 2–4 words/chunk, ≤1 `*keyword*`, ASR fixes.
6. **Write `plan.json`**: theme/source/voice/tail/captions/zooms/music + overlays following STYLE.md §5, every cue
   referenced to a word (`"@index"`). Facts in clippings must be web-verified (outlet, exact headline, date).
7. **Build + preview** stills at every overlay's busiest moment; fix overlaps, sizes, positions, typos.
8. **Render** (~2.5 min for 100 s on M4). Use `--audio-only` to re-mix music/SFX without re-rendering video,
   `--frames 0-299` for a quick partial test.
9. **QA checklist** before delivering:
   - contact sheet of the *output file*: nothing covers the face, no text in IG safe zones, no overlapping cards;
   - `ffprobe` → 1080×1920, 30 fps, BT.709, AAC 48 kHz; loudness ≈ −14 LUFS / −1 dBTP
     (`ffmpeg -i out.mp4 -af ebur128=peak=true -f null -`);
   - captions spelled right, keywords sensible; numbers as spoken; clipping facts verified;
   - deliver both `output/<name>.mp4` and `_nomusic.mp4`, plus a short note (what was added, flagged claims).

## 4. Faceless reels with the cloned voice (AI PM format)

```bash
tools/voice_server.sh                     # start ZONOS3 (MLX) on 127.0.0.1:1919; leave running while generating
P=aipm_w09; mkdir -p work/$P               # write work/$P/script.txt: one line per sentence, Devanagari + English terms
.venv/bin/python tools/voiceover.py --script work/$P/script.txt -o work/$P/voice.wav --best-of 2
#  -> voice.wav (-16 LUFS), voice.segments.json, words.json/words.txt (script words + timings)
#  write captions.txt + plan.json (no "source"; "background": "grid"; "theme": "aipm"; "voice": "work/$P/voice.wav")
python3 tools/render.py work/$P --name <final_name>
```

- Script tips: 1–2 sentences per line; `[pause=0.5]` at a line end for a longer beat; spell numbers as words when the
  phrasing matters ("बीस से ज़्यादा"). `--best-of 2..3` picks the take with the best voice similarity × clarity.
- Worked example: `work/aipm_demo/` → `output/aipm_demo_cloned_voice.mp4`.
- Stop the server when done (Ctrl-C / kill its PID) — it holds several GB of unified memory.

## 5. Voice profile

- Built by `tools/voice_capture.py --name theboringfounder --src MEDIA[:words.json] ...` from the creator's own
  reels: picks the cleanest 9–16 s sentence-bounded clips, writes `ref_01..06.wav` and a ~37 s `ref_long.wav`.
- Measured with ZONOS3's speaker encoder (cosine, 1.0 = identical): real voice across two videos 0.89; clone with
  `ref_long.wav` + speaker-CFG 1.5 ≈ 0.74; a different Hindi male voice 0.13. CFG 2.0 starts slurring words.
- Improve it by recording 2–3 minutes of clean, energetic Hinglish (same mic, quiet room) and re-running
  `voice_capture.py` with it as an extra `--src`.
- Engine: Zyphra ZONOS3-Mini (Apache-2.0, 43 languages incl. Hindi), local MLX server. The voice never leaves the Mac.

## 6. Tools reference

| tool | purpose |
|---|---|
| `tools/prepare.py` | raw video → `work/<p>/` proxy (H.264, BT.709 limited, CFR), cleaned `voice.wav`, `audio16k.wav`, `meta.json` |
| `tools/transcribe.py` | mlx-whisper large-v3-turbo word timestamps → `words.json`, `words.txt` |
| `tools/build_edit.py` | `plan.json` + `captions.txt` + `words.json` → `edit.json` (resolves `@refs`, default SFX, auto zooms) |
| `tools/preview.py` | render chosen frames of an edit into one labelled sheet (bundles once) |
| `tools/mix_audio.py` | voice + SFX + ducked music → `mix.wav` / `mix_nomusic.wav` at −14 LUFS |
| `tools/render.py` | build → mix → Remotion render (muted) → mux → `output/` (`--audio-only`, `--frames`) |
| `tools/contact_sheet.py` | timestamped frame grid of any video (references, sources, outputs) |
| `tools/voice_capture.py` | creator footage → voice profile in `assets/voice/<name>/` |
| `tools/voiceover.py` | text/script → cloned-voice wav + segments + aligned words (`--best-of`, `--check`) |
| `tools/align_vo.py` | script-first word timings for a generated voiceover |
| `tools/fetch_assets.py` | (re)download fonts, SFX, music, emoji, logos, textures; writes `assets/manifest.json` |
| `tools/setup.sh`, `tools/setup_voice.sh`, `tools/voice_server.sh` | environment + voice engine |
| `renderer/` | `npm run studio` opens Remotion Studio on the component gallery; `npm run typecheck` |

Adding a component: create it in `renderer/src/overlays/*.tsx` (props via `o`, local time `t`, absolute time `T`),
register it in that file's export map, add defaults in `overlays/index.tsx` (`DEFAULTS`) and `tools/build_edit.py`
(`SFX_DEFAULTS`), add an example to `renderer/src/demo-edit.json`, document it in docs/COMPONENTS.md.

## 7. Gotchas learned the hard way

- whisper on Hinglish: Latin-script prompts → English translation; 30 s windows → dropped sentences; a prompt that
  contains the utterance → those words are skipped. (All handled by the tools; keep the defaults.)
- ASR number normalisation is unreliable ("तीस लाख" became 30,000,000) — captions must follow what was *said*.
- Caption word gaps: the thick outline + active-word bump eat the space; keep `columnGap ≥ 0.36em`.
- Remotion reads `renderer/public/{assets,work}` symlinks — keep project media under `work/` or `assets/`.
- `uv` waits on a global cache lock while another `uv`/`uvx` command runs; use `UV_CACHE_DIR=~/.cache/uv-reel` in parallel jobs.
- Sources from the Instagram "Edits" app are full-range (`yuvj420p`); `prepare.py` converts to limited BT.709.

## 8. Licenses

See `assets/LICENSES.md`. Fonts OFL/Apache, SFX + music Mixkit free licenses, Fluent emoji MIT, textures CC0,
Remotion free for individuals/small teams (remotion.dev/license), ZONOS3-Mini Apache-2.0, whisper MIT.

## 9. What's not in git (and how to get it)

`.gitignore` keeps the repo small and shareable: no media, models, environments, renders, or private voice data.
Everything below is either re-creatable with one command or must be supplied by the creator.

| Ignored path | What it is | How to get it |
|---|---|---|
| `.venv/` | Python tools env (mlx-whisper, numpy, …) | `tools/setup.sh`, or `uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r pyproject.toml` |
| `renderer/node_modules/` | Remotion + headless Chrome | `tools/setup.sh`, or `cd renderer && npm install && npx remotion browser ensure` |
| `renderer/public/` | two symlinks the renderer serves files from | `ln -sfn ../../assets renderer/public/assets && ln -sfn ../../work renderer/public/work` (done by `setup.sh`) |
| `assets/fonts, sfx, music, emoji, logos, textures` | downloaded + normalised assets (names listed in the tracked `assets/manifest.json`) | `python3 tools/fetch_assets.py` — re-downloads all of them. Mixkit SFX/music may not be redistributed, so they are never committed |
| `assets/models/hf/` | mlx-whisper large-v3-turbo (~1.6 GB) | downloads automatically on the first `tools/transcribe.py` run |
| `assets/models/whisper/` | optional whisper.cpp models for quick `whisper-cli` checks | `curl -L -o assets/models/whisper/ggml-large-v3-turbo-q5_0.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin` |
| `vendor/zonos3/` | voice-clone engine + ~9 GB GGUF weights | `tools/setup_voice.sh` |
| `assets/voice/<name>/` | the creator's **private** voice profile | never shared. Build your own: `.venv/bin/python tools/voice_capture.py --name <you> --src <your_video.mp4>` (repeat `--src` for more footage) |
| `edited/`, `samples/` | creator's finished reels + other creators' reference reels | not downloadable (private / copyrighted) — get them from the creator. Their look is captured in the tracked `docs/refs/*.jpg` |
| `work/<project>/` media (`video.mp4`, `voice.wav`, `audio16k.wav`, mixes, `render_video.mp4`, `edit.json`) | per-project intermediates | talking head: put the raw video anywhere, then `python3 tools/prepare.py <raw.mp4> --name <project>`; faceless: `tools/voiceover.py --script work/<project>/script.txt -o work/<project>/voice.wav`. `edit.json` comes from `tools/build_edit.py` |
| `output/` | final reels (often > 100 MB, GitHub's file limit) | `python3 tools/render.py work/<project> --name <name>`; share finished reels via Drive/Instagram, not git |

Tracked worked examples keep only their text artifacts (`plan.json`, `captions.txt`, `script.txt`, `words.json/.txt`,
`meta.json`, `voice.segments.json`). To reproduce `edits_1`, copy the raw video (`Edits_1_20261119_102449.mp4`, from the
creator) locally, run `python3 tools/prepare.py <that file> --name edits_1`, then `python3 tools/render.py work/edits_1`.
`aipm_demo` re-renders from its script: start `tools/voice_server.sh`, run `tools/voiceover.py --script
work/aipm_demo/script.txt -o work/aipm_demo/voice.wav --best-of 2`, then `tools/render.py work/aipm_demo` (a new take
can differ slightly in timing — re-check `captions.txt` indices against the new `words.txt`).
