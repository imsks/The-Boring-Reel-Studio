#!/usr/bin/env bash
# One-time setup on an Apple Silicon Mac. Idempotent. Needs Homebrew.
#   tools/setup.sh            # everything
#   tools/setup.sh --no-voice # skip the ~10 GB voice-clone engine
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
command -v ffmpeg >/dev/null || brew install ffmpeg
command -v uv >/dev/null || brew install uv
command -v node >/dev/null || brew install node

[ -x .venv/bin/python ] || uv venv --python 3.12 .venv
UV_CACHE_DIR="${UV_CACHE_DIR:-$HOME/.cache/uv-reel}" uv pip install --python .venv/bin/python -r pyproject.toml

(cd renderer && npm install --no-audit --no-fund && npx remotion browser ensure)
mkdir -p renderer/public && ln -sfn ../../assets renderer/public/assets && ln -sfn ../../work renderer/public/work
mkdir -p work output

python3 tools/fetch_assets.py
[ "${1:-}" = "--no-voice" ] || tools/setup_voice.sh
echo "Setup complete. Smoke test: python3 tools/preview.py demo --every 3 -o work/demo.jpg"
