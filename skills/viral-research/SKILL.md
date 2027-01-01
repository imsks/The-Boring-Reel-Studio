---
name: viral-research
description: Researches what makes videos on a topic perform: outlier videos (views far above their channel's median), title and thumbnail patterns, hooks, formats, gaps nobody covers and questions people ask in comments; returns ideas ranked for this creator. Use when the user asks what to make next, how to make something go viral, competitor or trend research, or ideas for a topic.
---

# Viral research

Follow `agents/PROTOCOL.md`. Read-only: it never posts anything.

## Required inputs (ask if missing)
- Topic(s) or the creator's pillars (`work/yt_growth_2027/plan.md` or `studio.json`), audience and language.
- Platforms (YouTube long-form, Shorts, Instagram) and 3–10 reference channels if the user has them.

## Steps
1. Collect: with YouTube connected, the dashboard's research job uses the Data API (search + channel stats);
   otherwise use web search. For each candidate video: views, channel median views, age, length, title, hook (first
   line), thumbnail description.
2. Outlier score = views ÷ channel median (≥ 3× = outlier). Keep the top 10–20.
3. Extract patterns: title formulas, thumbnail elements, hook types, length, series. Note comment questions.
4. Gaps: what is asked but not answered well; what this creator can do uniquely (e.g. real interviews).
5. Output: ranked ideas (title, hook, format, why it can work, evidence links), saved as research notes.
   Cite every source; mark estimates as estimates.

## Never
Copy titles/thumbnails verbatim · present guesses as data.
