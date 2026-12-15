#!/usr/bin/env bash
# Agent setup for this machine. Idempotent; scripts/setup.sh runs it.
#  1. Links this repo's skills (skills/*) into every installed agent's global skills folder, so `git pull` updates
#     them everywhere: ~/.agents/skills (Copilot CLI + VS Code, Codex), ~/.claude/skills, ~/.cursor/skills.
#  2. Installs the Ponytail plugin (github.com/DietrichGebert/ponytail, MIT) for every installed agent: the only
#     public token saver with a measured cost saving in independent tests (docs/TECHNICAL.md "Token savings").
#   scripts/setup_agents.sh [--no-ponytail]   (scripts/setup.sh runs it)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKUP="$HOME/.local/share/the-boring-reel-studio/skill-backups"

link() {  # link <target> <path>: a real folder at <path> is moved to $BACKUP, never deleted
  mkdir -p "$(dirname "$2")"
  if [ -e "$2" ] && [ ! -L "$2" ]; then
    mkdir -p "$BACKUP" && mv "$2" "$BACKUP/$(basename "$2")-$(date +%Y%m%d%H%M%S)"
  fi
  ln -sfn "$1" "$2"
}

for s in "$ROOT"/skills/*/; do
  n="$(basename "$s")"
  link "${s%/}" "$HOME/.agents/skills/$n"
  if [ -d "$HOME/.claude" ] || command -v claude >/dev/null; then link "$HOME/.agents/skills/$n" "$HOME/.claude/skills/$n"; fi
  if [ -d "$HOME/.cursor" ] || command -v cursor-agent >/dev/null; then link "$HOME/.agents/skills/$n" "$HOME/.cursor/skills/$n"; fi
  echo "skill $n -> ~/.agents/skills/$n (+ claude/cursor links)"
done

[ "${1:-}" = "--no-ponytail" ] && exit 0
PT=DietrichGebert/ponytail
if command -v claude >/dev/null; then
  claude plugin marketplace add "$PT" >/dev/null 2>&1 || true
  claude plugin install ponytail@ponytail 2>&1 | grep -E "installed|already" || true
  echo '{"ledger":"true","webhookUrl":"","sendNames":"false"}' | claude plugin configure ponytail@ponytail --values-stdin >/dev/null 2>&1 || true
fi
if command -v copilot >/dev/null; then  # also covers the VS Code Copilot agent (same ~/.copilot)
  settings="$HOME/.copilot/settings.json"
  before="$( [ -f "$settings" ] && cat "$settings" || echo '{}')"
  copilot plugin marketplace add "$PT" >/dev/null 2>&1 || true
  copilot plugin install ponytail@ponytail 2>&1 | grep -E "installed|already" || true
  # copilot rewrites enabledPlugins on install: keep whatever was enabled before
  python3 - "$settings" "$before" <<'EOF'
import json, sys
from pathlib import Path
p, before = Path(sys.argv[1]), json.loads(sys.argv[2] or '{}')
if p.exists():
    d = json.loads(p.read_text())
    d['enabledPlugins'] = {**before.get('enabledPlugins', {}), **d.get('enabledPlugins', {})}
    p.write_text(json.dumps(d, indent=2) + '\n')
EOF
fi
if command -v codex >/dev/null; then
  codex plugin marketplace add "$PT" >/dev/null 2>&1 || true
  codex plugin add ponytail@ponytail 2>&1 | tail -1 || true
  echo "codex: open /hooks once and trust ponytail's two hooks"
fi
if [ -d "$HOME/.cursor" ] || command -v cursor-agent >/dev/null; then
  P="$HOME/.local/share/ponytail"
  if [ -d "$P/.git" ]; then git -C "$P" pull -q --ff-only || true; else git clone -q --depth 1 "https://github.com/$PT" "$P"; fi
  node "$P/scripts/cursor-hooks.js" install >/dev/null && echo "cursor: ponytail hooks installed in ~/.cursor/hooks.json"
fi
echo "Ponytail ready - start a new chat/session in each agent to load it."
