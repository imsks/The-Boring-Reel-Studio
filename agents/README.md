# Agents

Role specs any LLM or agent can run (Claude Code, GitHub Copilot CLI, Cursor, Codex, Gemini CLI, ChatGPT, local
models): give the agent the role file + `PROTOCOL.md`; it uses the procedures in `skills/` and the `./reel` CLI.
The dashboard (`./reel dashboard`) runs them in the background with the agent command set in Settings
(default: GitHub Copilot CLI).

| Agent | Mission | Gate |
|---|---|---|
| [Producer (orchestrator)](producer.md) | Move one content item from idea to published and reviewed, delegating to the other agents. | every gate of the agents it calls; never merges gates |
| [Breakdown editor](breakdown-editor.md) | Turn a recorded interview into a graded, teach-as-you-watch long-form episode. | blueprint, storyboard |
| [Shorts clipper](shorts-clipper.md) | Cut 5–8 vertical Shorts/Reels from every long-form. | shortlist, each storyboard |
| [Packager](packager.md) | Titles, thumbnails, description, chapters, tags and pinned comment for each video. | title + thumbnail pick |
| [Researcher](researcher.md) | Find outliers, patterns and gaps for the creator's topics; keep an ideas backlog. | none (read-only); ideas are proposals |
| [Analyst](analyst.md) | Keep the numbers honest: sync, explain and flag. | none (read-only) |
| [Mentor](mentor.md) | A senior YouTube strategist: 3 actions a week, honest critique, long-term direction. | actions are proposals the user accepts |
| [Publisher](publisher.md) | Publish exactly what was approved, where and when it was approved. | explicit "publish" per item and platform |
| [Fact & consent checker](fact-consent-checker.md) | Block publishing when claims, names or people are not cleared. | red flags block the Publisher |
