---
name: package
description: Packages a finished video for publishing: 10 title options, 3 thumbnail concepts rendered with the template engine, a description with a hook line and chapters, tags, a pinned comment and Shorts cross-links; checks the title against the first 60 seconds. Use when the user asks for titles, thumbnails, a description, chapters, tags, SEO, or "package/prepare this for YouTube or Instagram".
---

# Package

Follow `agents/PROTOCOL.md`. Works from the dashboard (Item → Package → Generate) or any agent via the CLI.

## Required inputs (ask if missing)
- The item (dashboard id) or project (`work/<p>`): transcript/blueprint, final duration, chapters (from `edl.json`).
- Platform(s) and audience; the series name (if any); the CTA (subscribe, next episode, link).

## Steps
1. Read the first 60 s of the transcript: the title must promise what the opening delivers.
2. Titles: 10 options across patterns (result, curiosity gap, number, contrarian, "I did X"), ≤ 60 chars, no
   clickbait the video doesn't pay off. Mark the top 3 with a one-line reason.
3. Thumbnails: 3 concepts = face frame (timestamp) + ≤ 4 words + one stamp/number;
   `./reel thumbnail <item> --at <sec> --text "..." [--stamp C]` (1280×720, < 2 MB).
4. Description: first 150 chars = the promise; then 3–5 lines of value, chapters from `edl.json` (0:00 first, ≥ 3,
   each ≥ 10 s), links, hashtags (≤ 5). Tags: 10–15. Pinned comment: a question that invites answers.
5. **Share the package draft** (dashboard shows it as a draft) and wait for the user's picks.

## Never
Promise something the video doesn't show · use other creators' faces/logos · claim unverified numbers.
