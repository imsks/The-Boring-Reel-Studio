#!/usr/bin/env bash
# Starts the local ZONOS3-Mini MLX TTS server on 127.0.0.1:1919 (needs tools/setup_voice.sh once).
# Health check: curl -s http://127.0.0.1:1919/v2/speakers | head -c 200
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/vendor/zonos3"
exec servers/mlx/scripts/serve.sh "$@"
