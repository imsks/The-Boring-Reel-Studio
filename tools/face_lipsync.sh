#!/usr/bin/env bash
# Lip-syncs every driving clip from tools/face_drive.py with LatentSync (vendor/latentsync) and joins them.
#   tools/face_lipsync.sh work/<p> [1.5|1.6]      -> work/<p>/face_lipsync.mp4 (25 fps, no audio)
# Resumable: finished sentences (drive/NN_ls.mp4) are skipped. Run under nohup/caffeinate for long reels.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
P="$(cd "$1" && pwd)" VER="${2:-1.6}"
if [ "$VER" = 1.6 ]; then CFG=configs/unet/stage2_512.yaml CKPT=checkpoints_16/latentsync_unet.pt
else CFG=configs/unet/stage2.yaml CKPT=checkpoints/latentsync_unet.pt; fi
cd "$ROOT/vendor/latentsync"
for v in "$P"/drive/[0-9][0-9].mp4; do
  n="${v%.mp4}"
  [ -s "${n}_ls.mp4" ] && continue
  .venv/bin/python -m scripts.inference --unet_config_path "$CFG" --inference_ckpt_path "$CKPT" \
    --inference_steps 20 --guidance_scale 1.5 --enable_deepcache \
    --video_path "$v" --audio_path "$n.wav" --video_out_path "${n}_ls.mp4" > "${n}_ls.log" 2>&1
  echo "$(basename "$n") done $(date +%T)"
done
# trim each to its exact frame count (LatentSync pads a few frames) so lips never drift, then join
python3 - "$P" <<'EOF'
import json, subprocess, sys
from pathlib import Path
p = Path(sys.argv[1]); d = p / 'drive'
frames = json.loads((d / 'frames.json').read_text())
parts = []
for i, n in enumerate(frames):
    out = d / f'{i:02d}_cut.mp4'
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', str(d / f'{i:02d}_ls.mp4'), '-an',
                    '-frames:v', str(n), '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', str(out)], check=True)
    parts.append(out)
(d / 'join.txt').write_text(''.join(f"file '{x.name}'\n" for x in parts))
subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i',
                str(d / 'join.txt'), '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p',
                str(p / 'face_lipsync.mp4')], check=True)
print(f'{p / "face_lipsync.mp4"}: {sum(frames)} frames ({sum(frames) / 25:.2f}s)')
EOF
