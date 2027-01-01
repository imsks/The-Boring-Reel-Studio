---
name: publish
description: Publishes a finished, approved video: YouTube upload or schedule with title, description, tags, chapters, thumbnail, playlist and captions through the dashboard's YouTube connection; Instagram is manual (post in the app, then mark it published with the URL). Runs pre-publish checks (title, thumbnail, description, chapters, captions, consent, facts) first. Use when the user says publish, upload, schedule, post, or mark as published.
---

# Publish

Follow `agents/PROTOCOL.md`. Publishing is an external action: **explicit yes for this item and platform**, every time.

## Required inputs (ask if missing)
- The item (dashboard id) with an approved package (title, description, tags, thumbnail) and the final video file.
- Platform(s); visibility (public/unlisted/private) or schedule time (timezone!); playlist.
- YouTube connected (Settings → Connect YouTube; the guide walks through the Google Cloud setup once).

## Steps
1. Run the checks: `./reel items check <item>` (or the dashboard checklist). Fix or get an explicit waiver.
2. **Show the publish summary** (platform, visibility/schedule, title, thumbnail, description head, checks) and wait
   for "publish".
3. YouTube: `./reel publish <item> --platform youtube_long [--schedule 2027-01-05T18:30:00+05:30] --yes`
   (uploads, sets the thumbnail, adds to the playlist). Then in YouTube Studio: end-screen elements, Test & Compare
   thumbnails (not available in the API).
4. Instagram: post from the phone app, then dashboard → item → Instagram → "Mark published" + URL (+ stats later).
5. Report the URL and the post-publish tasks (24 h / 48 h / 7 d review).

## Never
Publish without the explicit yes · publish over failing consent/fact checks · share OAuth tokens.
