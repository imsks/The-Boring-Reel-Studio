---
name: interview-breakdown
description: Turns a recorded job interview (or mock interview) into a teach-as-you-watch episode, like a mentor streaming the interview to a class - pauses after each question to explain what is really being asked and how to think about it, scores each answer 1-10 with what went well, what could be better and a pro tip, and builds a pro answer on screen (DSA, coding, system design, product, behavioural) marked as AI-generated; produces blueprint.md for the long-form edit. Use when the user wants an interview reviewed, scored, critiqued, turned into a learning video, or asks "how did I do / what should I improve".
---

# Interview breakdown

Follow `agents/PROTOCOL.md`. Output = `work/<p>/blueprint.md` (the design the user approves), then hand over to
`skills/edit-longform`. Score: `references/rubric.md` (1–10) · how to think + what to draw: `references/frameworks.md`.
Example of the edit mechanics: `work/interview_replay_01/build_plan.py`.

## Required inputs (ask if missing)
- Transcript with timings (`./reel start …` → `words.txt`) and who is who (speaker names, who is on camera).
- The role/level interviewed for and the round type (intro, DSA, coding, system design, product, HR).
- Consent for the other side (default: anonymous — no name, company, unit or identifying details; cut them from audio).

## The interview only (+ my take at the end)
Keep **the interview itself**: from the interviewer's first real question to the last answer. Cut the creator's talk to
the audience before the call (intros to camera, "join me"), greetings, small talk and audio problems.

After the interview, keep **only the creator's own opinion** of it, 20–60 s: how they think it went, what they'd do
differently, what comes next (e.g. "next is the system design round"). Cut the rest of the after-call chat: audience
Q&A, job-search logistics, anything about the company or the interviewer. Show it as a short closing chapter
("My take") before the report card, with English subtitles if it's in Hinglish. If the recording has no opinion,
ask the creator for a 30 s voice note or clip instead of inventing one.

## The feel: a mentor streaming this interview to a class
- **Pause after every question**: what the interviewer is really asking, the trap, how to think about it, and a short
  "your turn" countdown so viewers try it first.
- **During the answer**: live notes on the exact words (✓ did well · ⚠ could do better).
- **After the answer**: the pro answer **built on screen step by step** (code typed, array/graph drawn, system
  boxes and arrows added, funnel or metric tree), marked **"AI-generated illustration · not what <name> wrote in the
  interview"**; then the **score x/10**, did well / could do better, and one **pro tip**.
- The whole episode should feel like the goldmine (no separate "goldmine" section): every question teaches a way to
  think that works beyond this interview. Honest, kind, specific; the score judges the answer, never the person.

## Steps
1. Read the whole transcript once. Mark the interview start/end; list every question (asker, time, exact words) and
   its answer span.
2. For each question: type (see frameworks) · what is really being asked + the trap · how to think (2–3 must-haves) ·
   what was said (3 bullets) · ✓ did well / ⚠ could do better with the exact phrase · score (rubric) · the pro answer
   (framework + what to draw) · one pro tip.
3. Pick the **cold open** (the strongest moment + one scored moment, ≤ 45 s), the pause length per question (longer
   for the hardest), the **my take** clip (the creator's opinion after the call, 20–60 s), the **report card** (all
   scores + average) and the **3 things to improve**.
4. Flag every claim you can't verify (numbers, prices, names) and every identifying detail of other people.
5. Write `blueprint.md` (per question: the 4 beats, on-screen notes with phrases, the drawing steps, score, pro tip;
   packaging ideas; the check-before-publishing list). **Share it and wait for approval**, then `skills/edit-longform`.

## Never
Include the creator's talk to the audience before the interview or the after-call chat beyond their own opinion · score the person · invent what was said ·
present an AI drawing as the candidate's work · show a non-consenting person's identity · inflate a score to flatter.
