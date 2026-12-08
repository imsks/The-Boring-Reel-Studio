# Reel Editing Studio

Turn a raw video into a finished Instagram reel - captions, graphics, zooms, sound effects and music - just by
asking your AI assistant. You see a preview first, and nothing is made until you say **yes**.

Works on a Mac with Apple Silicon (M1 or newer), with GitHub Copilot (VS Code or CLI), Claude Code, Cursor or Codex.

## How it works

1. **Give it your video** - *"Edit ~/Downloads/my-video.mp4"*
2. **Check the preview** - one picture with a frame every 3 seconds opens on your screen
3. **Say yes, or what to change** - *"yes"*, or *"captions smaller, use the Vercel logo at 12 s"*
4. **Get your reel** - in the `output` folder, plus a copy without music for adding trending audio in Instagram

## Things you can say

| To | Say |
|---|---|
| Edit a video in my usual style | `Edit ~/Downloads/my-video.mp4` |
| Edit it like a reel I like | `Edit ~/Downloads/my-video.mp4 like samples/photo-row-serif-title.mp4` |
| Save a reel I like (Instagram, YouTube, TikTok) | `Save https://www.instagram.com/reel/... to samples` |
| Make a reel without filming, in my voice | `Make an AI PM reel in my voice from this script: ...` |
| Make a reel with my face and voice, without filming | `Make a reel like the Jensen one about <topic>` |
| Use my own recorded voiceover (sounds most natural) | `Use my voiceover ~/Downloads/vo.m4a for a reel about <topic>` |
| Teach the cloned voice more of my real voice | `Add ~/Downloads/vo.m4a to my voice training and retrain` |
| Approve the preview | `yes` |
| Change the preview | `Change: captions smaller, drop the sticker at 40 s` |
| Change only the music | `Same edit, music quieter` |
| See how much AI each reel used and what it cost | `How many tokens and dollars did my edits use?` |
| Know what an edit will cost before starting | `How much will ~/Downloads/my-video.mp4 need?` |
| Compare AI models on the same test video | `Run the model eval` (or in Terminal: `make eval-all`) |
| Try one more model | `Run the eval with gpt-6.2-sol` (or `make eval MODEL=gpt-6.2-sol`) |
| See which model edits best for the money | `Show the eval report` |
| Set up a new Mac | `Set up this repo on this Mac` |
| Move my cloned voice + face to another Mac | `Export my clone bundle` (then AirDrop it and say `Import my clone bundle`) |

Tip: start a **new chat for every video** - it is faster and uses far less AI.

## Styles

| Style | What it looks like |
|---|---|
| **My usual style** (default) | big bold captions, cards and logos above my head, zooms, a "SAVE THIS" ending · [preview](edited/tech-talking-head.jpg) |
| **Faceless, in my voice** | no camera needed: animated slides with my cloned voice · [preview](edited/aipm-faceless.jpg) |
| **Cinematic documentary, faceless** | dark space, a glowing night-side planet, 3D page stacks and point clouds, wide gold titles and numbers, film grain; my cloned voice · [reference](samples/cinematic-3d-documentary.jpg) · [example](examples/fde-day01-tokens-context-window.jpg) |
| **My face, no filming** | paper explainer on top, my lip-synced face below, karaoke captions; my recorded or cloned voice · [preview](examples/jensen-returns-nvidia-face.jpg) |
| **Paper explainer, my face in a frame** | my video in a photo frame on a paper page that moves to make room for diagrams, big serif key phrases with a highlighter, captions that light up as I speak · [reference](samples/paper-diagram-explainer.jpg) |
| **Quote card** | small captions over a picture with one key line · [preview](samples/quote-card-small-captions.jpg) |
| **Photo row + quote** | three photos and a quote at the top, tiny captions · [preview](samples/photo-row-serif-title.jpg) |
| **Plain captions** | just small, clean captions · [preview](samples/plain-centered-captions.jpg) |
| **Split-screen explainer** (tech) | graphics and labels on top, me below, full-screen diagrams for the deep dives · [preview](samples/split-screen-explainer.jpg) · [preview 2](samples/split-screen-explainer-binary.jpg) |
| **Calm explainer series** ("30 days of …") | series title on top, me in a rounded frame in the middle, plain captions, and simple animations below (circles, boxes, moving dots) that move as I explain; almost no sound effects · [preview](samples/title-face-micro-animations.jpg) |

Like a reel you saw? Send its link and say *"save it to samples"* - it becomes a style you can ask for.
All saved styles: [samples](samples/README.md) · reels made so far: [examples](examples/README.md).

## Which AI edits best?

Every model you try edits the same 32-second test clip and gets the same two replies: one change request, then
"yes". `make eval-all` does it all on its own - each model in turn edits the clip, an AI judge grades the reels and
the report is rebuilt (`make eval-all MODELS=all` tries every model Copilot offers; `make models` lists them with
their prices). Each run gets a score out of 100 from automatic checks, the AI judge and your own blind rating
(`make rate`). The cost of each run is what Copilot actually charged. The results are in
[evals/README.md](evals/README.md), with the full log of every run in `evals/report.html` (`make report` opens it).

## Set it up (once per Mac)

Install [Homebrew](https://brew.sh), open the Terminal app and paste:

```bash
brew install git-lfs && git lfs install
git clone https://github.com/imsks/video-editing.git ~/Documents/Codebase/Personal/video-editing
cd ~/Documents/Codebase/Personal/video-editing && tools/setup.sh
```

The first setup downloads about 23 GB (mostly the voice-cloning and lip-sync engines) and takes a while. Or just ask your AI
assistant: *"Set up this repo on this Mac"*.

Your cloned voice and face are private, so they are not on GitHub. On your old Mac say *"Export my clone bundle"*,
AirDrop the file it makes in Documents, and on the new Mac say *"Import my clone bundle"*. Never put that file in
OneDrive, Google Drive or any other cloud.

## Where your files are

| Folder | What's inside |
|---|---|
| `output/` | your finished reels, full quality (stay on this Mac) |
| `examples/` | every reel made so far, as smaller copies (saved to GitHub) |
| `samples/` | reels you liked, used as styles |
| `edited/` | your own earlier reels |
| `logs/token_usage.csv` | how much AI each reel used and what it cost |
| `evals/` | AI model comparisons: the leaderboard and the full log of every test run |

Editing, transcription and the cloned voice run on your Mac. Your AI assistant only sees text (the transcript and
the plan) and preview pictures. Videos are backed up to your private GitHub repo.

## For developers

How everything works inside - every tool and command, setup details, what is in git, token savings, open-sourcing:
**[docs/TECHNICAL.md](docs/TECHNICAL.md)**. Rules the AI follows: [AGENTS.md](AGENTS.md). House style:
[docs/STYLE.md](docs/STYLE.md).
