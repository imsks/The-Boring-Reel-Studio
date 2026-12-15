#!/usr/bin/env python3
"""Runs in a venv with PyTorch + demucs: separate the vocals of a track (same math as `demucs --two-stems vocals`).

  python demucs_separate.py <in.wav> <out/vocals.wav>      -> vocals.wav + no_vocals.wav next to it (44.1 kHz stereo)
"""
import os
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from demucs.apply import apply_model
from demucs.pretrained import get_model

src, out = Path(sys.argv[1]), Path(sys.argv[2])
model = get_model('htdemucs')
model.eval()
wav, sr = sf.read(str(src), dtype='float32', always_2d=True)
if sr != model.samplerate:
    sys.exit(f'{src} is {sr} Hz; demucs needs {model.samplerate} Hz input')
if wav.shape[1] == 1:
    wav = np.repeat(wav, 2, axis=1)
x = torch.from_numpy(wav.T.copy())
ref = x.mean(0)
x = (x - ref.mean()) / ref.std()
device = os.environ.get('REEL_DEMUCS_DEVICE', 'cpu')
with torch.no_grad():
    sources = apply_model(model, x[None], device=device, split=True, overlap=0.25, progress=False)[0]
sources = sources * ref.std() + ref.mean()
vocals = sources[model.sources.index('vocals')]
rest = sources.sum(0) - vocals
out.parent.mkdir(parents=True, exist_ok=True)
sf.write(str(out), vocals.T.numpy(), model.samplerate, subtype='PCM_16')
sf.write(str(out.with_name('no_vocals.wav')), rest.T.numpy(), model.samplerate, subtype='PCM_16')
print(out)
