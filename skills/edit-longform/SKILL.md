---
name: edit-longform
description: Edits long-form 16:9 YouTube videos (interviews, podcasts, talks, screen recordings) from a raw recording with The Boring Reel Studio: cuts by quoted phrase, removes dead air, a camera column + analysis panel layout, speaker-labelled captions, chapters, pause moments, breakdowns and an end screen. Use when the user wants a long YouTube video edited, a raw interview/podcast turned into an episode, or a vertical recording re-edited for 16:9.
---

# Edit long-form (16:9)

Follow `agents/PROTOCOL.md` (ask if inputs are missing → share the design → build only after "yes"). Repo rules:
`AGENTS.md`. Worked example: `work/interview_replay_01/` (cut script, captions config, plan builder).

## Required inputs (ask if missing)
- The raw recording (file path, or a link the user owns), and who is on camera / who is only audio.
- The episode's goal and format (e.g. *interview replay, graded*; *podcast highlights*; *tutorial*), target length.
- Consent: may other people be shown/named? Default: keep them anonymous.
- Language(s) spoken; subtitles wanted in which language.

## Steps
```bash
R=<raw_snake_name>; P=<episode_snake_name>
./reel start <raw video> --name $R --lang en --prompt "<names + jargon>"      # transcript of the raw (words.json)
./reel longform find work/$R "phrase one" "phrase two"                         # word indices for cut points
# write work/$P/cut.json (rows of clips by phrase + freezes for pauses/breakdowns; see reelstudio/longform.py)
./reel longform assemble work/$P        # -> assembled.mp4, edl.json, speaker-tagged words, video.mp4 + voice.wav
# write work/$P/captions.json (word_fix, text_fix, override for translated parts), then:
./reel longform captions work/$P        # -> captions.txt ("[I]" / "[S]" speaker chunks)
# write work/$P/plan.json: "width": 1920, "height": 1080, source.size [w,h] of the camera, source.frame = camera
#   column, captions {x, w, align: left, speakers}, overlays (hud, chapter, qcard, notes, pause, breakdown, funnel,
#   formula, tree, report, endscreen, dim — docs/COMPONENTS.md "custom"). A plan builder script (see the example) keeps
#   every cue anchored to a phrase.
./reel storyboard work/$P --every 30    # STOP: share storyboard + timeline + flagged claims, wait for "yes"
./reel render work/$P --name <kebab-name> --approved
```

## Design rules
- Cold open (≤ 45 s) with the 2–3 strongest moments, then a title card that states the promise.
- Chapters every 2–4 min; a HUD shows the chapter and progress (grades for graded formats).
- Cut dead air (`gap` 0.7 s → `keep` 0.3 s) and off-topic chatter; never cut *inside* an answer to change its meaning.
- One card at a time in each panel zone; captions at the panel bottom, labelled by speaker.
- End: recap/report card + a 12 s end screen with empty slots for YouTube's end-screen elements.

## QA (before delivering)
`ffprobe` 1920×1080, 30 fps, BT.709 · loudness ≈ −14 LUFS · a contact sheet of the OUTPUT at 8+ key moments ·
no sensitive names in `words.json` of the cut (grep) · `pytest -q` if code changed.

## Never
Publish from this skill (that's `publish`) · keep a non-consenting person identifiable · change the speaker's meaning.
