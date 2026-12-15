# Responsible use

The Boring Reel Studio can clone a voice and lip-sync a face. That is powerful for a creator who wants to make reels
without filming every day - and harmful if it is pointed at someone else. These rules are part of the project.

## Clone only yourself

- Train a clone of **your own** voice and face, or of someone who gave you clear, written consent for this use.
- `reel clone init <name> --consent "..."` records that consent (who, what, when) next to the training data. Every
  training step refuses to run without it. The statement must come from the person being cloned.
- Never clone public figures, celebrities, colleagues or anyone from footage you downloaded. Reels *about* a person
  (e.g. a news story about a CEO) are fine when they are voiced by **your** clone and say so.
- Agents working in this repo follow the same rule (AGENTS.md) and refuse to clone anyone else.

## Say when it is AI

- Reels with a cloned voice or a lip-synced face are AI-generated. Turn on the platform's AI label when you post
  (Instagram "AI info", TikTok "AI-generated content", YouTube "altered or synthetic content").
- Don't use a clone to make it look like a real person said or did something they didn't.

## Keep private things private

- Everything runs on your machine. Your footage, voice profile, trained voice model and face library stay in
  `assets/voice/` and `assets/creator/`, which are never committed. Move them only with `reel clone export` +
  AirDrop/USB - never a cloud drive, never a public repo.
- `studio.json` (your profile) is git-ignored by default.

## Respect other people's work

- `samples/` holds reels by other creators, saved as private style references. Don't publish them; `reel oss export`
  leaves them out. Recreate a *look*, never copy someone's content.
- News clippings must be real: verify outlet, exact headline and date, quote only the headline and the outlet's own
  one-line description, credit the source. Never let a clipping contradict what the speaker says.
- Use only assets you have a licence for (assets/LICENSES.md). Brand logos are for nominative use only.

## Licences to check before you earn money with a reel

- LatentSync's face detector uses InsightFace models, licensed for **non-commercial research** only.
- Remotion is free for individuals and small teams; companies above that need a Remotion licence.
- Mixkit music may not be registered with Content ID.

Found misuse of this project, or a way around these safeguards? Report it privately: [CONTRIBUTING.md](../CONTRIBUTING.md#security).
