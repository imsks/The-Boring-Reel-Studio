#!/usr/bin/env bash
# Moves the creator's private clone data between Macs (never upload it; AirDrop or a USB drive only).
#   tools/clone_bundle.sh export [name]          -> ~/Documents/<name>-clone-YYYYMMDD.tar
#   tools/clone_bundle.sh import <bundle.tar>    -> assets/voice/<name>/ + assets/creator/<name>/
# Holds the voice profile + trained RVC model/index, the source reels, clean vocals, training set and face library.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
case "${1:-}" in
  export)
    NAME="${2:-theboringfounder}" OUT="$HOME/Documents/${2:-theboringfounder}-clone-$(date +%Y%m%d).tar"
    tar -cf "$OUT" -C "$ROOT/assets" --exclude "creator/$NAME/wav" --exclude '*/no_vocals.wav' \
      "voice/$NAME" "creator/$NAME"
    ls -lh "$OUT" ;;
  import)
    tar -xf "$2" -C "$ROOT/assets"
    ls "$ROOT/assets/voice" "$ROOT/assets/creator" ;;
  *) echo "usage: $0 export [name] | import <bundle.tar>" >&2; exit 2 ;;
esac
