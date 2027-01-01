---
name: shorts-from-longform
description: Finds the 5–8 best self-contained 30–60 second moments in a long-form video or its transcript and cuts them into vertical Shorts/Reels with hooks and captions, linking back to the long-form. Use when the user wants Shorts, Reels, clips or highlights from a podcast, interview or long video.
---

# Shorts from long-form

Follow `agents/PROTOCOL.md`. Uses the vertical pipeline (`skills/edit-reel`).

## Required inputs (ask if missing)
- The long-form project (`work/<p>/words.json` + `edl.json`) or a raw video + transcript.
- Platforms (YouTube Shorts, Instagram Reels — which accounts) and how many clips.
- The look (a preset from `styles/`, default the profile's look).

## Steps
1. Score candidate moments: a complete thought in ≤ 60 s, a hook in the first 2 s (a number, a claim, a question),
   payoff before the end, no context needed. Prefer: surprising numbers, strong one-liners, before/after fixes.
2. **Share the shortlist** (start–end, hook line, why it works, title idea) and wait for picks.
3. For each pick: `./reel start <raw> --name <p>_short_<n> --keep "<s>-<e>"` → captions + plan (preset) →
   `./reel storyboard` → approval → `./reel render`.
4. Caption/description: a hook line + "Full episode: <long-form title>" (link added at publish time).

## Never
Cut a quote so it means something else · clip a non-consenting person.
