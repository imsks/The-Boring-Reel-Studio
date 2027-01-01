# The Boring Reel Studio

Tell your AI assistant what to edit and it turns your raw video into a finished vertical reel: captions, graphics,
zooms, sound and music. You approve a preview first. It can even make reels in your own cloned voice, without filming.
Everything runs on your computer. Free and open source (MIT).

## Set up: one line

Paste this into your AI assistant (GitHub Copilot, Claude Code, Cursor or Codex):

> Set up The Boring Reel Studio on this machine: run `git clone https://github.com/imsks/The-Boring-Reel-Studio the-boring-reel-studio && cd the-boring-reel-studio && make`, then fix anything `./reel doctor` reports.

Or run that command in a terminal yourself. A Mac needs [Homebrew](https://brew.sh); Linux or Windows (WSL2) needs
ffmpeg, Node.js and [uv](https://docs.astral.sh/uv/). Editing works everywhere; cloning your voice and face
needs an Apple Silicon Mac (the first setup downloads ~18 GB for it). Running `make` again is always safe.

## Edit a video

1. Say *"Edit ~/Downloads/my-video.mp4"*
2. A preview opens: one picture with a frame every 3 seconds
3. Say *"yes"*, or what to change: *"captions smaller, show the Vercel logo at 12 s"*
4. Your reel lands in `output/`, plus a copy without music (for adding trending audio in the app)

The first time, it asks your name, the language you speak, how captions should read, your brand colour and your call
to action, and remembers them.

## Two looks

| Talking head (default) | Faceless, in your voice |
|---|---|
| [![Talking head](edited/tech-talking-head.jpg)](edited/tech-talking-head.mp4) | [![Faceless](edited/aipm-faceless.jpg)](edited/aipm-faceless.mp4) |
| You on camera: bold captions, cards and logos above your head, zoom cuts, an end card with your call to action | No camera: animated screens over your cloned (or recorded) voice |

Want a different look? Share a reel you like: *"Edit my video like https://www.instagram.com/reel/..."*. The assistant
saves it as a private reference and copies its look into a new style you can ask for by name.

## Things you can say

| To | Say |
|---|---|
| Edit in your usual look | `Edit ~/Downloads/my-video.mp4` |
| Copy a reel's look | `Edit ~/Downloads/my-video.mp4 like <reel link>` |
| Change the preview | `Change: captions smaller, drop the sticker at 40 s` |
| Change only the music | `Same edit, music quieter` |
| Make a reel without filming | `Make a faceless reel in my voice from this script: ...` |
| Use your own voiceover | `Use my voiceover ~/Downloads/vo.m4a for a reel about <topic>` |
| Clone your voice and face (once) | `Clone my voice and face from these videos: ~/Movies/a.mp4 ~/Movies/b.mp4` |
| A reel with your face, without filming | `Make a reel with my face about <topic>` |
| Update your profile | `Update my profile: captions in Spanish, accent colour #FF5A36` |
| See what each reel cost in AI | `How many tokens and dollars did my edits use?` |
| Move your clone to another Mac | `Export my clone bundle` (AirDrop it, then `Import my clone bundle`) |
| Edit a long YouTube video (16:9) | `Edit ~/Downloads/podcast.mp4 as a long-form YouTube episode` |
| Turn an interview into a graded episode | `Review my interview ~/Downloads/interview.mp4 and grade every answer` |
| Cut Shorts from a long video | `Make 6 Shorts from work/interview_replay_01` |
| Titles, thumbnails, description | `Package interview replay 01 for YouTube` |
| What to make next | `Research what's going viral about AI interviews` |
| Weekly growth review | `Review my channel this week` |
| Publish | `Publish interview replay 01 on YouTube, Tuesday 6:30 pm` (asks before it posts) |

Tip: start a new chat for every video. It is faster and uses far less AI.

## Your clone (optional)

Give the assistant 10-15 minutes of your own videos and it trains a clone of **your** voice and face on your Mac. You
confirm your consent in your own words first; cloning anyone else is not allowed
([responsible use](docs/RESPONSIBLE_USE.md)). Turn on the platform's AI label when you post. Your clone never leaves
your computer unless you export it.

## Growth Studio dashboard

One page on your own computer to run the channel: an idea board (Idea → … → Published → Reviewed) for YouTube
long-form, Shorts and Instagram Reels, the package of every video (titles, description, chapters, tags), template
thumbnails with your face, the checks to pass before publishing, YouTube upload and scheduling, your numbers
(views, CTR, where people stop watching) and a weekly mentor note with 3 things to do next.

- Open it: `./reel dashboard` (it opens http://127.0.0.1:4750 in your browser; only your computer can see it).
- Keep it always running, with the background jobs (sync every 6 h, Sunday review, reminders):
  `./reel dashboard --install` (remove with `--uninstall`).
- Bring in the videos you already edited: **Import projects** on the board.
- Connect YouTube: Settings → YouTube walks you through it (about 10 minutes, free, your own Google project).
- Instagram has no connection: mark a post as published, paste its link and type its numbers.
- The AI parts (titles, research, weekly review) run your coding agent in the background (GitHub Copilot CLI by
  default, or Claude Code, Codex, Gemini: Settings → Agent). They are drafts: nothing changes until you approve.
  Nothing is ever published without you pressing the button and confirming.

## Where your files are

| Folder | What's inside |
|---|---|
| `output/` | your finished reels |
| `work/` | one folder per reel: transcript, captions and plan |
| `studio.json` | your profile: name, language, captions, brand (private) |
| `styles/` | the looks, one file each |
| `samples/` | reels you liked, saved as private references |

## For developers

How it works, every command, adding looks, components and engines: [docs/TECHNICAL.md](docs/TECHNICAL.md) · rules
the AI follows: [AGENTS.md](AGENTS.md) · editing style: [docs/STYLE.md](docs/STYLE.md) · contributing:
[CONTRIBUTING.md](CONTRIBUTING.md) · licence: [MIT](LICENSE). Made by
[@theboringfounder](https://www.instagram.com/theboringfounder/); the two example reels are theirs.
