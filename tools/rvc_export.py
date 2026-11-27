#!/usr/bin/env python3
"""Export a small RVC voice model from an Applio training checkpoint (G_<step>.pth), e.g. mid-training.

  cd vendor/applio && .venv/bin/python ../../tools/rvc_export.py theboringfounder [G_2400.pth]

Writes assets/voice/<name>/rvc/<name>_<epoch>e_<step>s.pth; build the index with
  .venv/bin/python core.py index --model-name <name> --index-algorithm Auto  (then copy logs/<name>/*.index there).
"""
import json
import sys
from pathlib import Path

import torch

sys.path.insert(0, '.')
from rvc.train.process.extract_model import extract_model  # noqa: E402
from rvc.train.utils import HParams  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
name = sys.argv[1]
log = Path('logs') / name
g = log / (sys.argv[2] if len(sys.argv) > 2 else max(log.glob('G_*.pth'), key=lambda p: int(p.stem[2:])).name)
ckpt = torch.load(g, map_location='cpu', weights_only=False)
hps = HParams(**json.loads((log / 'config.json').read_text()))
step, epoch = int(g.stem[2:]), ckpt.get('iteration', 0)
out = ROOT / 'assets' / 'voice' / name / 'rvc' / f'{name}_{epoch}e_{step}s.pth'
out.parent.mkdir(parents=True, exist_ok=True)
(out.parent / 'model_info.json').write_text((log / 'model_info.json').read_text())
extract_model(ckpt=ckpt['model'], sr=hps.data.sample_rate, name=name, model_path=str(out), epoch=epoch, step=step,
              hps=hps, vocoder=json.loads((log / 'config.json').read_text()).get('vocoder', 'HiFi-GAN'))
print(out)
