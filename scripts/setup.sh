#!/usr/bin/env bash
# One-time setup of The Boring Reel Studio (`make` runs it). Safe to re-run after a `git pull`.
#   scripts/setup.sh [--no-voice] [--no-clone] [--no-agents]
# macOS: installs what it needs with Homebrew. Linux / Windows (WSL2): install ffmpeg, Node.js 20+, uv and git-lfs
# first. Editing works everywhere; the voice clone and lip-sync engines need Apple Silicon (~18 GB).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
VOICE=1 CLONE=1 AGENTS=1
for arg in "$@"; do
  case "$arg" in
    --no-voice) VOICE=0 ;; --no-clone) CLONE=0 ;; --no-agents) AGENTS=0 ;;
    *) echo "unknown option $arg" >&2; exit 2 ;;
  esac
done
need() { command -v "$1" >/dev/null 2>&1; }
APPLE_SILICON=0
[ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ] && APPLE_SILICON=1

# 1. System tools
if [ "$(uname -s)" = Darwin ]; then
  need brew || { echo "install Homebrew first: https://brew.sh" >&2; exit 1; }
  export HOMEBREW_NO_INSTALL_UPGRADE=1 HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK=1  # don't upgrade unrelated formulae
  for tool in ffmpeg uv node git-lfs; do need "$tool" || brew install "$tool"; done
else
  for tool in ffmpeg ffprobe node npm uv; do
    need "$tool" || { echo "install $tool first (e.g. sudo apt install ffmpeg nodejs npm; uv: https://docs.astral.sh/uv/)" >&2; exit 1; }
  done
fi
if [ -d .git ]; then
  ln -sf ../../scripts/git-hooks/pre-commit .git/hooks/pre-commit  # refuses videos committed without Git LFS
  if need git-lfs; then  # videos kept in Git LFS (a private studio's reels); optional, so a failure only warns
    git lfs install >/dev/null && git lfs pull || echo "warning: git lfs pull failed - videos stay as pointer files" >&2
  fi
fi

# 2. Python (the `reel` CLI) and the Remotion renderer
[ -x .venv/bin/python ] || uv venv --python 3.12 .venv
EXTRA=whisper  # faster-whisper (CPU / CUDA)
[ "$APPLE_SILICON" = 1 ] && EXTRA=mac  # mlx-whisper on the Apple GPU
uv pip install --python .venv/bin/python -e ".[$EXTRA]"
(cd renderer && npm install --no-audit --no-fund && npx remotion browser ensure)
mkdir -p renderer/public work output
ln -sfn ../../assets renderer/public/assets && ln -sfn ../../work renderer/public/work

# 3. Sounds and music (Mixkit's licence allows them in your videos, not in this repo)
./reel assets

# 4. Voice clone + lip-sync engines (Apple Silicon), each in its own venv under vendor/
if [ "$APPLE_SILICON" = 1 ] && [ "$VOICE" = 1 ]; then  # ZONOS3-Mini text-to-speech (Apache-2.0), ~10 GB
  Z="$ROOT/vendor/zonos3"
  [ -d "$Z/.git" ] || git clone --depth 1 --recurse-submodules --shallow-submodules https://github.com/Zyphra/ZONOS3-Mini.git "$Z"
  (cd "$Z" && git submodule update --init --recursive --depth 1 && uv sync --locked --package zonos3-mlx)
  [ -f "$Z/servers/ggml/gguf/backbone-ptq.gguf" ] \
    || uvx --from 'huggingface_hub[cli]' hf download Zyphra/ZONOS3-Mini --include 'gguf/*' --local-dir "$Z/servers/ggml"
fi
if [ "$APPLE_SILICON" = 1 ] && [ "$CLONE" = 1 ]; then  # LatentSync lip-sync (Apache-2.0) + Applio voice training (MIT), ~8 GB
  LS="$ROOT/vendor/latentsync" AP="$ROOT/vendor/applio"
  if [ ! -d "$LS/.git" ]; then  # MPS fork, pinned, plus our fixes
    git clone https://github.com/jadnohra/LatentSync.git "$LS"
    git -C "$LS" checkout -q e10d0870f3f055368d9ce629341e640dbe415b56
    git -C "$LS" apply "$ROOT/scripts/patches/latentsync-mps.patch"
  fi
  # without mediapipe: only LatentSync's training scripts use it, and PyPI no longer has its pinned release
  (cd "$LS" && { [ -x .venv/bin/python ] || uv venv -q -p 3.11 .venv; } \
    && uv pip install -q --python .venv/bin/python -r <(grep -v '^mediapipe' requirements-mps.txt))
  [ -f "$LS/checkpoints/latentsync_unet.pt" ] \
    || uvx --from huggingface_hub hf download ByteDance/LatentSync-1.5 latentsync_unet.pt whisper/tiny.pt --local-dir "$LS/checkpoints"
  if [ ! -d "$AP/.git" ]; then
    git clone https://github.com/IAHispano/Applio.git "$AP"
    git -C "$AP" checkout -q b04a24baec709cbfac1e4bb9e960dde730906b62
  fi
  (cd "$AP" && { [ -x .venv/bin/python ] || uv venv -q -p 3.12 .venv; } \
    && uv pip install -q --python .venv/bin/python python-ffmpeg demucs -r requirements-engine.txt \
    && .venv/bin/python core.py prerequisites --no-exe)
fi

# 5. The edit-reel skill in your AI agents (Copilot, Claude Code, Cursor, Codex)
if [ "$AGENTS" = 1 ]; then scripts/setup_agents.sh; fi

./reel doctor || true
echo "Setup complete. Ask your AI agent: \"Edit ~/Downloads/my-video.mp4\""
