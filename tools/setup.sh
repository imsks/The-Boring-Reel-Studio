#!/usr/bin/env bash
# One-time setup on an Apple Silicon Mac. Idempotent. Needs Homebrew.
#   tools/setup.sh                        # everything
#   tools/setup.sh --no-voice             # skip the ~10 GB voice-clone engine
#   tools/setup.sh --no-clone             # skip the ~8 GB face lip-sync + voice-training engines (tools/setup_clone.sh)
#   tools/setup.sh --no-agents            # skip skill links + Ponytail (tools/setup_agents.sh)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
VOICE=1 AGENTS=1 CLONE=1
for arg in "$@"; do
  case "$arg" in
    --no-voice) VOICE=0 ;;
    --no-clone) CLONE=0 ;;
    --no-agents) AGENTS=0 ;;
    *) echo "unknown option $arg" >&2; exit 2 ;;
  esac
done
# install bottles only: upgrading other formulae fails on Macs with outdated Command Line Tools
export HOMEBREW_NO_INSTALL_UPGRADE=1 HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK=1
command -v ffmpeg >/dev/null || brew install ffmpeg
command -v uv >/dev/null || brew install uv
command -v node >/dev/null || brew install node
command -v git-lfs >/dev/null || brew install git-lfs
git lfs install >/dev/null && git lfs pull   # videos in samples/ edited/ examples/ (no-op when already there)
ln -sf ../../tools/git-hooks/pre-commit .git/hooks/pre-commit   # refuses videos committed without LFS

[ -x .venv/bin/python ] || uv venv --python 3.12 .venv
UV_CACHE_DIR="${UV_CACHE_DIR:-$HOME/.cache/uv-reel}" uv pip install --python .venv/bin/python -r pyproject.toml

(cd renderer && npm install --no-audit --no-fund && npx remotion browser ensure)
mkdir -p renderer/public && ln -sfn ../../assets renderer/public/assets && ln -sfn ../../work renderer/public/work
mkdir -p work output

python3 tools/fetch_assets.py
[ "$VOICE" = 1 ] && tools/setup_voice.sh
[ "$CLONE" = 1 ] && tools/setup_clone.sh
[ "$AGENTS" = 1 ] && tools/setup_agents.sh
echo "Setup complete. Smoke test: python3 tools/preview.py demo --every 3 -o work/demo.jpg"
