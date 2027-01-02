# Frameworks: think it through, then build it on screen

Goal: the viewer feels *in the room*. Pause right after the question, explain what the interviewer is really
asking and how to think about it, let them try, then build a strong answer on screen step by step, the way a mentor
streaming the interview to a class would.

## Every question, in the same 4 beats

1. **The question** (card, the interviewer's words) → **pause**: "What is he really asking?" + "How would you start?"
   (3–5 s countdown).
2. **How to think about it** (mentor): the question type, the 2–3 things a strong answer must cover, the trap.
3. **The answer** (the real one plays) with live notes: ✓ did well · ⚠ could do better, on the exact words.
4. **The pro version**: the framework below, **built on screen step by step**, then the score (x/10) and a pro tip.

## Question types → how to think → what gets drawn

| Type | How to think (the framework) | Built on screen |
|---|---|---|
| **DSA / algorithms** | restate + examples → brute force + its cost → the pattern (two pointers, sliding window, hashing, BFS/DFS, DP, heap, binary search) → optimise → edge cases → time/space | the array/string/tree/graph drawn cell by cell, pointers moving, a DP table filling, then the Big-O |
| **Coding / implementation** | clarify inputs/outputs → signature → happy path → edge cases → tests → complexity | code typed line by line (`terminal`), the key line highlighted, a test case run |
| **System design** | requirements (functional + non-functional) → scale numbers → API → data model → high-level boxes → deep dive on the bottleneck → trade-offs | boxes and arrows added one at a time (client → LB → services → cache → DB → queue), numbers on the arrows, the bottleneck in red |
| **Debugging / incident** | reproduce → narrow down → hypothesis → fix → prevent | a timeline with the hypothesis steps |
| **Project deep-dive** | goal → what we shipped → metric before/after → what I learned | steps (`flow`) + a before→after number |
| **Product / metrics** | clarify the metric → funnel → segment → hypotheses → prioritise → experiment; metric tree for "which metric" | `funnel`, `tree`, `formula` |
| **Behavioural** | STAR: situation, task, action, result (+ learning) | four steps, the result as a number |
| **Intro / what's next** | who → scope → one proof → what I want + what I bring | steps |

## The disclaimer (always)

Anything drawn or written on screen that is not from the recording carries a small fixed label:
**"AI-generated illustration · not what Sachin wrote in the interview"** (use the creator's name from `studio.json`).
We cannot see the screen in the interview; never present a drawing as the candidate's own work.

## Components

Existing: `qcard`, `pause`, `notes`, `breakdown` (steps), `terminal` (code), `flow`, `funnel`, `tree`, `formula`,
`grade`, `report`. A `board` component for DSA/system-design drawings (cells, pointers, boxes, arrows, built step by
step, with the disclaimer) is planned; until it exists, use `terminal` + `flow` + `breakdown` steps.
