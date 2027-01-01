---
name: channel-review
description: Weekly channel review and mentoring for YouTube and Instagram: reads analytics (views, watch time, CTR and impressions, retention curves, subscribers, manual Instagram stats), finds where viewers drop and the transcript line at each drop, compares against goals, and writes 3 concrete actions plus a critique of the latest video. Use when the user asks how the channel is doing, for a weekly review, growth advice, a mentor, or why a video under-performed.
---

# Channel review (analyst + mentor)

Follow `agents/PROTOCOL.md`. Read-only analysis; actions are proposals the user accepts in the dashboard.

## Required inputs (ask if missing)
- Data: dashboard database (`~/.config/reelstudio/studio.db`, synced from YouTube every 6 h) or exported stats.
- Goals and cadence (default: 1 long-form + 5 Shorts per week), the content pillars.

## Steps
1. This week vs last: views, watch hours, subscribers, CTR, impressions, average view duration (YouTube);
   Instagram manual stats per post.
2. Per new video: CTR vs channel median (< 3 % after 48 h → new thumbnail/title), retention curve: the 2–3 biggest
   drops → the transcript line at that time (`work/<p>/words.json`) → why (slow intro, list, tangent, no payoff).
3. Wins: anything at ≥ 2× the channel median in 24 h → follow-up video or Shorts.
4. Write the report: 3 actions (specific, doable this week, each with the evidence), a critique of the latest
   video (hook, pacing, packaging), calendar check vs cadence.

## Never
Blame the algorithm without evidence · recommend buying views/engagement · leak private analytics.
