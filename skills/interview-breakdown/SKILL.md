---
name: interview-breakdown
description: Turns a recorded job interview (or mock interview, podcast Q&A, pitch) into a graded, teach-as-you-watch episode: finds each question, grades each answer with a fixed rubric, writes the stronger answer with a reusable framework, picks pause-and-answer moments, the "goldmine" section and the cold open, and produces blueprint.md for the long-form edit. Use when the user wants an interview reviewed, graded, critiqued, turned into a learning video, or asks "how did I do / what should I improve".
---

# Interview breakdown

Follow `agents/PROTOCOL.md`. Output = `work/<p>/blueprint.md` (the design the user approves), then hand over to
`skills/edit-longform`. Rubric: `references/rubric.md` · frameworks: `references/frameworks.md` · example:
`work/yt_growth_2027/interview-breakdown-01-blueprint.md` (local) and `work/interview_replay_01/build_plan.py`.

## Required inputs (ask if missing)
- Transcript with timings (`./reel start …` → `words.txt`) and who is who (speaker names, who is on camera).
- The role/level interviewed for and the round type (intro, product, system design, coding, HR).
- Consent for the other side (default: anonymous — no name, company, unit or identifying details; cut them from audio).
- Tone: honest and kind; grades visible? (default yes) — grades judge answers, never the person.

## Steps
1. Read the whole transcript once. List every question (asker, time, exact words) and answer span.
2. For each answer: what was asked (the *intent*, incl. hidden traps like "did it work?"), what was said (3 bullets),
   ✓ strengths / ⚠ gaps with the exact moment (phrase) they happen, the grade (rubric), the stronger answer
   (pick a framework), one lesson line.
3. Pick 3 **pause moments** (the hardest questions), the **goldmine** (most valuable section for viewers), the
   **cold open** (2–3 strongest lines + one graded moment), the **report card** and **3 fixes**.
4. Flag every claim you can't verify (numbers, prices, names) and every identifying detail of other people.
5. Write `blueprint.md` (chapters, notes with phrases, breakdown text, packaging ideas, the check-before-publishing
   list). **Share it and wait for approval**, then run `skills/edit-longform`.

## Never
Grade the person · invent what was said · show a non-consenting person's identity · hide a low grade to flatter.
