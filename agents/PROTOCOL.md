# Working protocol — every skill and agent in this studio

Any LLM or agent (Claude Code, GitHub Copilot, Cursor, Codex, Gemini CLI, ChatGPT, a local model) follows the same
five steps. Skills link here; agents inherit it.

1. **Understand.** Restate the request in one line. Name the skill(s) you will use.
2. **Check inputs — ask, don't guess.** Every skill lists its *required inputs*. If one is missing, ambiguous or
   contradicts the repo (`studio.json`, `AGENTS.md`), ask **once**, batching all questions, each with a sensible
   default the user can accept. If the user already answered, don't ask again.
3. **Share the final design, then wait.** Before anything that renders, publishes, spends money, deletes, or
   changes code/data beyond a draft, show the design: the plan, storyboard, blueprint, package draft, schema or diff
   summary — plus open risks and flagged claims. Proceed only on an explicit "yes / ok / go / approved".
   A change request → update the design → show it again.
4. **Build exactly what was approved.** Scope creep goes back to step 3. Keep changes small and reversible.
5. **Verify and report.** Run the checks (tests, QA sheet, pre-publish checks), then report in plain words: what was
   done, where the output is, what was verified, what is flagged, what it cost (tokens, $, API quota), what's next.

## Always

- Facts: never invent numbers, quotes, headlines or people. Verify claims about the world; flag what you could not
  verify. Don't put words in the creator's mouth; captions stay verbatim (fix only transcription slips).
- People: footage of anyone other than the creator needs consent, or keep them anonymous (no face, name, company).
- Privacy: tokens and footage stay on this machine; never commit secrets, raw footage, or `~/.config/reelstudio/`.
- External actions (publish, upload, post, email, delete): only after an explicit yes for *that* action.
- Cost: prefer the cheapest path that meets the bar; say up front when something is slow or expensive.
- Portability: call the `./reel` CLI, not tool-specific features, so any agent can repeat the work.

## Never

- Skip the approval gate because it "looks fine".
- Keep going silently after a failure; stop, explain, propose the fix.
- Recreate platform watermarks/logos or put text in platform UI safe zones.
