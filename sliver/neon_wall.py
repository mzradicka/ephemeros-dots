#!/usr/bin/env python3
"""Turns a drawn wallpaper to neon: neon_wall.py <picture> <out.jpg>
Night blue in the dark, the reds hot, lit windows yellow or cyan, and a glow round them."""
import sys
import numpy as np
from PIL import Image, ImageFilter
im = Image.open(sys.argv[1]).convert("RGB")
if im.width > 2560: im = im.resize((2560, round(im.height * 2560 / im.width)), Image.LANCZOS)
a = np.asarray(im).astype("float32") / 255; h, w = a.shape[:2]
hi, lo = a.max(2), a.min(2); sat = (hi - lo) / np.maximum(hi, 1e-4); g = a @ np.array([.3, .59, .11], "float32")
yellow = np.clip((np.minimum(a[..., 0], a[..., 1]) - a[..., 2] - .12) * 4.5, 0, 1); red = np.clip((a[..., 0] - np.maximum(a[..., 1], a[..., 2]) - .16) * 3.2, 0, 1) * (1 - yellow)
stops = np.array([(1, 3, 12), (8, 18, 44), (26, 44, 88), (52, 92, 146), (150, 214, 236)], "float32") / 255; pos = [0, .16, .36, .6, 1]
o = np.stack([np.interp(np.clip(g * 1.12, 0, 1), pos, stops[:, i]) for i in range(3)], -1)
# each sign and window takes one colour, yellow or cyan: the same number spreads through it
k = max(1, w // 860); m = yellow[::k, ::k] > .3; ids = np.where(m, np.random.default_rng(5).permutation(m.size).reshape(m.shape) + 1, 0)
for _ in range(90):
    q = np.pad(ids, 1); ids = np.where(m, np.maximum.reduce([ids, q[:-2, 1:-1], q[2:, 1:-1], q[1:-1, :-2], q[1:-1, 2:]]), 0)
q = np.pad(ids, 2); ids = np.where(m, ids, np.maximum.reduce([q[2 + y:q.shape[0] - 2 + y, 2 + x:q.shape[1] - 2 + x] for y in (-1, 0, 1) for x in (-1, 0, 1)]))
cell = (np.repeat(np.repeat(ids, k, 0), k, 1)[:h, :w] % 7 < 3); cell = np.pad(cell, ((0, h - cell.shape[0]), (0, w - cell.shape[1])))[..., None]
lamp = np.where(cell, np.array([0, .9, 1], "float32"), np.array([1, .92, .06], "float32")) * np.clip(hi * 1.15, 0, 1)[..., None]
hot = np.array([1, .03, .3], "float32") * np.clip(hi * 1.2, 0, 1)[..., None] + np.clip(hi - .85, 0, 1)[..., None] * 1.2
o = o * (1 - (yellow + red).clip(0, 1)[..., None]) + lamp * yellow[..., None] + hot * red[..., None]
light = Image.fromarray(((lamp * yellow[..., None] + hot * red[..., None] * .8).clip(0, 1) * 255).astype("uint8"))
glow = sum(np.asarray(light.filter(ImageFilter.GaussianBlur(w / k))).astype("float32") / 255 * q for k, q in ((300, .5), (90, .55), (28, .4)))
o = 1 - (1 - o.clip(0, 1)) * (1 - (glow * .8).clip(0, 1)); Image.fromarray((o * 255).astype("uint8")).save(sys.argv[2], quality=92)
