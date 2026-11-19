#!/usr/bin/env bash
# Installs the local voice-clone TTS engine (Zyphra ZONOS3-Mini, Apache-2.0) with its Apple Silicon MLX server.
# Idempotent: safe to re-run. Result: vendor/zonos3 with .venv + GGUF weights in vendor/zonos3/servers/ggml/gguf.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DST="$ROOT/vendor/zonos3"
mkdir -p "$ROOT/vendor"

if [ ! -d "$DST/.git" ]; then
  git clone --depth 1 --recurse-submodules --shallow-submodules https://github.com/Zyphra/ZONOS3-Mini.git "$DST"
else
  git -C "$DST" submodule update --init --recursive --depth 1
fi

cd "$DST"
uv sync --locked --package zonos3-mlx
if [ ! -f servers/ggml/gguf/backbone-ptq.gguf ]; then
  uvx --from 'huggingface_hub[cli]' hf download Zyphra/ZONOS3-Mini --include 'gguf/*' --local-dir servers/ggml
fi
ls -la servers/ggml/gguf | head -40
echo "ZONOS3 ready. Start with: tools/voice_server.sh"
