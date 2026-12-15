"""Model evals: which LLM edits best for the money? Every model edits the same test clip with the same scripted replies.

  runs.py    test cases, driving Copilot CLI through an edit, collecting a run into evals/runs/<run>/
  score.py   automated checks (compliance, captions, plan, media) -> scores.json
  judge.py   blind LLM judge + blind human rating
  report.py  evals/README.md leaderboard + report.html (every run in full)
"""
