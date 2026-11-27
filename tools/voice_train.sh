#!/usr/bin/env bash
# Trains the creator's personal RVC voice model locally with Applio (vendor/applio, Apple GPU). Private: never upload.
#   tools/voice_train.sh [name] [epochs]
# Dataset: assets/creator/<name>/rvc_dataset/*.wav (clean, music-free speech). Model: assets/voice/<name>/rvc/
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAME="${1:-theboringfounder}" EPOCHS="${2:-300}"
DS="$ROOT/assets/creator/$NAME/rvc_dataset" OUT="$ROOT/assets/voice/$NAME/rvc"
cd "$ROOT/vendor/applio"
PY=.venv/bin/python
# preprocess/extract once; train resumes from the latest G_/D_ checkpoint in logs/<name>/
if [ ! -f logs/"$NAME"/filelist.txt ]; then
$PY core.py preprocess --model-name "$NAME" --dataset-path "$DS" --sample-rate 40000 --cpu-cores 8 \
  --cut-preprocess Automatic --chunk-len 3.0 --overlap-len 0.3
$PY core.py extract --model-name "$NAME" --f0-method rmvpe --sample-rate 40000 --cpu-cores 8 --gpu 0 \
  --embedder-model contentvec
fi
$PY core.py train --model-name "$NAME" --sample-rate 40000 --total-epoch "$EPOCHS" --batch-size 8 \
  --save-every-epoch 50 --save-every-weights --gpu 0 --vocoder HiFi-GAN --index-algorithm Auto
$PY core.py index --model-name "$NAME" --index-algorithm Auto
MODEL="$($PY "$ROOT/tools/rvc_export.py" "$NAME" | tail -1)"
cp logs/"$NAME"/*.index "$OUT/$NAME.index"
# tools/voiceover.py applies this model to every generated line
"$ROOT/.venv/bin/python" - "$ROOT/assets/voice/$NAME/profile.json" "$(basename "$MODEL")" "$NAME.index" <<'EOF'
import json, sys
p, model, index = sys.argv[1:]
prof = json.load(open(p))
prof['rvc'] = {'model': f'rvc/{model}', 'index': f'rvc/{index}', 'index_rate': 0.75, 'protect': 0.33}
json.dump(prof, open(p, 'w'), ensure_ascii=False, indent=1)
EOF
ls -la "$OUT"
