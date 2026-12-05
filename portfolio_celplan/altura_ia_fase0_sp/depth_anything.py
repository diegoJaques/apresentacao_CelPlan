#!/usr/bin/env python3
"""Roda Depth Anything V2 Small (zero-shot, CPU) na ortofoto 2017 extraída dos pontos coloridos."""
import glob, numpy as np, rasterio, torch
from PIL import Image
from transformers import pipeline
p = pipeline('depth-estimation', model='depth-anything/Depth-Anything-V2-Small-hf', device='cpu')
for f in sorted(glob.glob('r1m/MDS_color_*[0-9].tif')):
    a = rasterio.open(f).read(); rgb = np.clip(np.moveaxis(a[2:5], 0, -1), 0, 255).astype('uint8')
    d = p(Image.fromarray(rgb))['predicted_depth']
    d = torch.nn.functional.interpolate(d[None] if d.dim() == 3 else d[None, None], size=rgb.shape[:2], mode='bilinear')[0, 0].numpy()
    np.save(f[:-4] + '_da.npy', d.astype('float32')); print(f)
