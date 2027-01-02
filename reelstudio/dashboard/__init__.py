"""The Boring Content Studio: the local dashboard (`reel dashboard`) for planning, packaging, publishing and measuring videos.

  db.py         SQLite store (~/.config/reelstudio/studio.db; REEL_HOME overrides the folder)
  checks.py     pre-publish best-practice checks (the UI and `reel items check` share them)
  agent.py      background agent runner (any agent CLI, default GitHub Copilot CLI): job -> draft -> approve -> apply
  thumbnails.py template thumbnails: face frame (ffmpeg) + <= 4 words + stamp, Remotion still 1280x720
  youtube.py    YouTube OAuth (loopback + PKCE) and the Data / Analytics / Reporting APIs over urllib
  scheduler.py  YouTube sync every 6 h, weekly review, reminders, post-publish tasks
  service.py    launchd (macOS) / systemd --user (Linux) service
  server.py     127.0.0.1-only HTTP server: JSON API under /api/*, the SPA in static/, /media for previews
"""
