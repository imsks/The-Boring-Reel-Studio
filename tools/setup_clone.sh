#!/usr/bin/env bash
# Installs the face + voice-training engines for the creator clone (Apple Silicon, all local). Idempotent.
#   vendor/latentsync  LatentSync 1.5 lip-sync (Apache-2.0; MPS fork, pinned) + tools/patches/latentsync-mps.patch
#   vendor/applio      Applio RVC voice training/conversion (MIT, pinned) + base models
# ~8 GB download. Private clone data (voice model, face library) comes from tools/clone_bundle.sh import.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/vendor"
LS="$ROOT/vendor/latentsync" AP="$ROOT/vendor/applio"
LS_COMMIT=e10d0870f3f055368d9ce629341e640dbe415b56 AP_COMMIT=b04a24baec709cbfac1e4bb9e960dde730906b62
export UV_CACHE_DIR="${UV_CACHE_DIR:-$HOME/.cache/uv-reel}"

if [ ! -d "$LS/.git" ]; then
  git clone https://github.com/jadnohra/LatentSync.git "$LS"
  git -C "$LS" checkout -q "$LS_COMMIT"
  git -C "$LS" apply "$ROOT/tools/patches/latentsync-mps.patch"
fi
(cd "$LS" && { [ -x .venv/bin/python ] || uv venv -q -p 3.11 .venv; } \
  && uv pip install -q --python .venv/bin/python -r requirements-mps.txt)
[ -f "$LS/checkpoints/latentsync_unet.pt" ] || uvx --from huggingface_hub hf download ByteDance/LatentSync-1.5 \
  latentsync_unet.pt whisper/tiny.pt --local-dir "$LS/checkpoints"

if [ ! -d "$AP/.git" ]; then
  git clone https://github.com/IAHispano/Applio.git "$AP"
  git -C "$AP" checkout -q "$AP_COMMIT"
fi
(cd "$AP" && { [ -x .venv/bin/python ] || uv venv -q -p 3.12 .venv; } \
  && uv pip install -q --python .venv/bin/python python-ffmpeg -r requirements-engine.txt \
  && .venv/bin/python core.py prerequisites --no-exe)
echo "Clone engines ready. Import your private clone data: tools/clone_bundle.sh import <bundle.tar>"
