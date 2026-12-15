#!/usr/bin/env python3
"""Runs inside the Applio venv (cwd vendor/applio): export a small RVC voice model from a training checkpoint.

  python rvc_export.py <name> <out_dir> [G_<step>.pth]      -> prints <out_dir>/<name>_<epoch>e_<step>s.pth
"""
import json
import sys
from pathlib import Path

import torch

sys.path.insert(0, '.')
from rvc.train.process.extract_model import extract_model  # noqa: E402
from rvc.train.utils import HParams  # noqa: E402

name, out_dir = sys.argv[1], Path(sys.argv[2])
log = Path('logs') / name
g = log / (sys.argv[3] if len(sys.argv) > 3 else max(log.glob('G_*.pth'), key=lambda p: int(p.stem[2:])).name)
ckpt = torch.load(g, map_location='cpu', weights_only=False)
config = json.loads((log / 'config.json').read_text())
hps = HParams(**config)
step, epoch = int(g.stem[2:]), ckpt.get('iteration', 0)
out = out_dir / f'{name}_{epoch}e_{step}s.pth'
out.parent.mkdir(parents=True, exist_ok=True)
(out.parent / 'model_info.json').write_text((log / 'model_info.json').read_text())
extract_model(ckpt=ckpt['model'], sr=hps.data.sample_rate, name=name, model_path=str(out), epoch=epoch, step=step,
              hps=hps, vocoder=config.get('vocoder', 'HiFi-GAN'))
print(out)
