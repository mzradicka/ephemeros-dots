#!/usr/bin/env python3
"""Draws the rough ink artwork the shell is dressed in: draw.py <out dir> [picture]
Everything is drawn four times too large and scaled down. Middles repeat, so
what is uneven about an edge fades out where one repeat meets the next."""
import math, os, random, sys
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

OUT, PIC = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
S = 4
INK, BODY, STEEL, EDGE, BONE = (10, 8, 10), (19, 14, 20), (43, 33, 41), (104, 86, 102), (230, 217, 210)
RED, HOT, YEL = (168, 34, 56), (241, 54, 94), (227, 210, 46)

def canvas(w, h): return Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
def save(im, name):
    im.resize((im.width // S, im.height // S), Image.LANCZOS).save(os.path.join(OUT, name), optimize=True)

def smooth(rng, n, cell):
    """n samples of soft noise in -1..1"""
    k = max(2, int(n / cell) + 3); v = rng.uniform(-1, 1, k); x = np.arange(n) / cell; i = x.astype(int); f = x - i; f = f * f * (3 - 2 * f)
    return v[i] * (1 - f) + v[np.minimum(i + 1, k - 1)] * f

def blotch(w, h, cell, seed):
    """soft noise over an area that repeats at its edges, 0..1"""
    rng = np.random.default_rng(seed); out = np.zeros((h, w)); amp = 1; tot = 0
    while cell >= 6:
        gy, gx = max(1, round(h / cell)), max(1, round(w / cell)); g = rng.random((gy, gx))
        y, x = np.arange(h) * gy / h, np.arange(w) * gx / w; yi, xi = y.astype(int), x.astype(int)
        fy, fx = (y - yi)[:, None], (x - xi)[None]; fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
        a, b = g[yi % gy][:, xi % gx], g[yi % gy][:, (xi + 1) % gx]; c, d = g[(yi + 1) % gy][:, xi % gx], g[(yi + 1) % gy][:, (xi + 1) % gx]
        out += amp * ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy); tot += amp; amp *= .55; cell /= 2
    return out / tot

def ragged(pts, amp, seed, still=(), nicks=0.05):
    """a polygon with a hand's wobble and bites out of it; `still` are (axis, value) seams"""
    rng = np.random.default_rng(seed); out = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        L = math.hypot(x1 - x0, y1 - y0); n = max(2, int(L / 2.2)); nx, ny = -(y1 - y0) / L, (x1 - x0) / L
        d = smooth(rng, n, 9) * amp * .7 + smooth(rng, n, 2.5) * amp * .45
        for i in range(n):
            if rng.random() < nicks: d[i:i + int(rng.integers(1, 4))] += rng.uniform(1, 2.6) * amp
        for i in range(n):
            t = i / n; x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t; k = 1.0
            for ax, v in still: k = min(k, abs((x if ax == "x" else y) - v) / 14)
            out.append(((x + nx * d[i] * k) * S, (y + ny * d[i] * k) * S))
    return out

def stroke(d, pts, width, colour, seed, dry=0.0, taper=True):
    """a pen or brush line along pts, uneven in weight, broken where it runs dry"""
    rng = np.random.default_rng(seed); path = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(2, int(math.hypot(x1 - x0, y1 - y0) / .5))
        path += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n)]
    n = len(path); w = width * (1 + .38 * smooth(rng, n, 26)); gone = (smooth(rng, n, 16) + 1) / 2 < dry; wob = smooth(rng, n, 30) * width * .22
    for i, (x, y) in enumerate(path):
        if gone[i]: continue
        r = w[i] / 2 * (min(1, i / 14 + .25, (n - i) / 14 + .1) if taper else 1)
        if r > .12: d.ellipse([(x + wob[i] - r) * S, (y + wob[i] - r) * S, (x + wob[i] + r) * S, (y + wob[i] + r) * S], fill=colour)

def hatch(im, shade, colour, seed, angle=52, gap=4.2, weight=1.7):
    """engraver's shading: parallel lines that swell where shade(x, y) is dark"""
    rng = random.Random(seed); d = ImageDraw.Draw(im); W, H = im.width / S, im.height / S
    a = math.radians(angle); ux, uy, vx, vy = math.cos(a), math.sin(a), -math.sin(a), math.cos(a); R = math.hypot(W, H); t = -R
    while t < R:
        t += gap * rng.uniform(.72, 1.3); lim = rng.uniform(.05, .34); s = -R; wob = rng.uniform(0, 6)
        while s < R:
            s += .7; x, y = W / 2 + vx * t + ux * s, H / 2 + vy * t + uy * s
            if not (0 <= x < W and 0 <= y < H): continue
            k = shade(x, y) - lim
            if k > 0:
                r = min(1, k * 1.7) * weight / 2; o = math.sin(s / 9 + wob) * .35
                d.ellipse([(x + vx * o - r) * S, (y + vy * o - r) * S, (x + vx * o + r) * S, (y + vy * o + r) * S], fill=colour)

def splat(d, x, y, spread, n, colour, seed, big=2.4):
    rng = random.Random(seed)
    for _ in range(n):
        r = big * rng.random() ** 3 + .25; q = spread * rng.random() ** 1.6; a = rng.uniform(0, 6.283); px, py = x + math.cos(a) * q, y + math.sin(a) * q
        d.ellipse([(px - r) * S, (py - r * rng.uniform(.6, 1)) * S, (px + r) * S, (py + r) * S], fill=colour)

def mask(im, poly):
    m = Image.new("L", im.size, 0); ImageDraw.Draw(m).polygon(poly, fill=255); return m
def inside(im, m):
    a = np.array(im); a[..., 3] = (a[..., 3].astype(int) * np.array(m) // 255).astype("uint8"); return Image.fromarray(a)

def metal(w, h, seed, tones, cell=70, tile=None):
    """a flat of ink washes in a few hard-edged tones, as a colourist lays them"""
    tw, th = tile or (w, h); n = blotch(tw, th, cell, seed); q = np.quantile(n, np.linspace(0, 1, len(tones) + 1)[1:-1]); idx = np.digitize(n, q)
    a = np.array(tones, "uint8")[idx]; reps = (math.ceil(h / th) + 1, math.ceil(w / tw) + 1, 1); a = np.tile(a, reps)
    return a

def body(w, h, poly, seed, tones, l=0, t=0, cw=None, ch=None, cell=70):
    im = canvas(w, h); cw, ch = cw or w, ch or h; a = metal(w * S, h * S, seed, tones, cell * S, (cw * S, ch * S)); a = np.roll(a, (t * S, l * S), (0, 1))[:h * S, :w * S]
    rgba = np.dstack([a, np.full(a.shape[:2], 255, "uint8")]); return inside(Image.fromarray(rgba), mask(im, poly))

def outline(im, pts, ink, seed, still, line=EDGE):
    """black brush outside, a chipped light edge just within it"""
    d = ImageDraw.Draw(im); p = [(x / S, y / S) for x, y in pts]
    rng = np.random.default_rng(seed); n = len(p); w = ink * (1 + .33 * smooth(rng, n, 12)); keep = [min([1] + [abs((x if ax == "x" else y) - v) / 12 for ax, v in still]) for x, y in p]
    for i in range(n):
        (x0, y0), (x1, y1) = p[i], p[(i + 1) % n]; r = (w[i] * keep[i] + ink * (1 - keep[i])) / 2
        d.line([x0 * S, y0 * S, x1 * S, y1 * S], fill=INK, width=max(1, int(r * 2 * S))); d.ellipse([(x0 - r) * S, (y0 - r) * S, (x0 + r) * S, (y0 + r) * S], fill=INK)

def inset(pts, by):
    cx = [p[0] for p in pts]; cy = [p[1] for p in pts]; mx, my = (min(cx) + max(cx)) / 2, (min(cy) + max(cy)) / 2; W, H = max(cx) - min(cx), max(cy) - min(cy)
    return [(mx + (x - mx) * (W - 2 * by) / W, my + (y - my) * (H - 2 * by) / H) for x, y in pts]

DARK = [(13, 9, 14), (17, 12, 18), (21, 15, 22), (17, 12, 18), (25, 18, 26)]

def panel():
    w = h = 640; b = 120; still = [("x", b), ("x", w - b), ("y", b), ("y", h - b)]
    pts = [(5, 30), (13, 20), (24, 6), (112, 5), (119, 5), (w - 119, 5), (w - 98, 5), (w - 92, 12), (w - 40, 12), (w - 34, 5), (w - 24, 5), (w - 5, 25), (w - 5, h - 74), (w - 12, h - 66), (w - 12, h - 38), (w - 38, h - 6), (96, h - 6), (88, h - 13), (34, h - 13), (27, h - 6), (18, h - 6), (5, h - 20)]
    p = ragged(pts, 1.25, 3, still); im = body(w, h, p, 5, [(15, 11, 16), (17, 12, 18), (19, 14, 20), (16, 11, 17)], b, b, w - 2 * b, h - 2 * b, 34); m = mask(im, p)
    lay = canvas(w, h)
    # lit metal showing at the corners, shaded back into the dark by hand
    hatch(lay, lambda x, y: max(0, 1 - math.hypot(x - 4, y - 4) / 96) * .95, (70, 55, 69, 255), 11, 48, 4.4, 1.9)
    hatch(lay, lambda x, y: max(0, 1 - math.hypot(x - w + 4, y - h + 4) / 116) * 1.1, (74, 58, 72, 255), 12, 48, 4.2, 2.1)
    hatch(lay, lambda x, y: max(0, 1 - math.hypot(x - w, y - h) / 72) * .9, (74, 58, 72, 255), 13, -38, 4.6, 1.5)
    hatch(lay, lambda x, y: max(0, 1 - math.hypot(x - w + 6, y - 2) / 74) * .8, (88, 30, 44, 255), 14, -52, 4.2, 1.8)
    im = Image.alpha_composite(im, inside(lay, m)); outline(im, p, 5.2, 6, still); d = ImageDraw.Draw(im)
    q = inset(pts, 6)
    for i, (u, v) in enumerate(zip(q, q[1:] + q[:1])):
        edge = abs(u[0] - v[0]) > 150 or abs(u[1] - v[1]) > 150
        stroke(d, [u, v], 1.5, EDGE + (255,), 40 + i, dry=0 if edge else .3, taper=not edge)
    for x, y in ((26, 32), (24, h - 34)):    # bolts
        d.ellipse([(x - 4.6) * S, (y - 4.6) * S, (x + 4.6) * S, (y + 4.6) * S], fill=INK); d.ellipse([(x - 3.2) * S, (y - 3.2) * S, (x + 3.2) * S, (y + 3.2) * S], fill=(92, 75, 90)); stroke(d, [(x - 2.4, y + 1.6), (x + 2.4, y - 1.6)], 1.1, INK, int(x))
    splat(d, w - 60, h - 60, 60, 60, INK, 5); splat(d, 60, 40, 54, 34, (62, 48, 60), 6, 1.5)
    save(im, "panel.png")

def plate(name, seed, pts, w=200, h=58, l=60, r=60, tones=None, side=None):
    """the small plates of the bar, twice the size they are shown at"""
    still = [("x", l), ("x", w - r)]; p = ragged(pts, 1.5, seed, still, .06); im = body(w, h, p, seed, tones or [(27, 20, 27), (34, 26, 33), (43, 33, 41), (34, 26, 33)], l, 0, w - l - r, h, 46); m = mask(im, p); lay = canvas(w, h)
    hatch(lay, lambda x, y: max(0, 1 - math.hypot((x - w) * .8, y - h) / 62) * 1.05, INK + (255,), seed + 1, 50, 5, 2.6)
    hatch(lay, lambda x, y: max(0, 1 - math.hypot((x - 2) * 1.1, y - h) / 40) * .8, INK + (255,), seed + 2, 50, 5, 2.2)
    im = Image.alpha_composite(im, inside(lay, m)); outline(im, p, 6, seed + 3, still); d = ImageDraw.Draw(im); q = inset(pts, 8)
    for i, (u, v) in enumerate(zip(q, q[1:] + q[:1])):
        if (u[1] + v[1]) / 2 >= h * .62: continue
        if abs(u[0] - v[0]) > 60 and u[1] == v[1]:
            for x0, x1 in ((u[0], l), (w - r, v[0])): stroke(d, [(x0, u[1]), (x1, u[1])], 1.9, (128, 108, 124, 255), seed + 9 + i, dry=.3)
            d.rectangle([l * S - 2 * S, (u[1] - .75) * S, (w - r + 2) * S, (u[1] + .75) * S], fill=(112, 94, 109, 255))
        else: stroke(d, [u, v], 2, (128, 108, 124, 255), seed + 9 + i, dry=.3)
    splat(d, 24, h * .6, 22, 16, INK, seed, 1.8)
    if side:
        for i in range(7): stroke(d, [(9 + i * .9, 9), (8 + i * .9, h - 10)], 1.5, side + (255,), seed + 60 + i, dry=.2)
    save(im, name)

def paint(name, w, h, l, r, colour, seed, tail, lead=8, scars=INK):
    """a swipe of house paint: solid through the middle, bristle marks where it stops"""
    rng = np.random.default_rng(seed); im = canvas(w, h); d = ImageDraw.Draw(im); n = int(h * 1.5); still = [("x", l), ("x", w - r)]
    env = smooth(rng, n, 7)
    for i in range(n):
        y = 3 + (h - 6) * i / (n - 1); e = abs(i / (n - 1) - .5) * 2
        x1 = w - 2 - tail * (rng.random() ** 1.5 * .75 + .25 * (env[i] + 1) / 2) * (1 if e < .9 else .6) ; x0 = 1 + lead * rng.random() ** 2
        c = tuple(int(max(0, min(255, v * rng.uniform(.9, 1.06)))) for v in colour) + (255,); t = 1.5
        gaps = [] if e > .97 else [(a, a + rng.uniform(2, 13)) for a in rng.uniform(w - r + 4, w, int(rng.integers(0, 4)))]
        x = x0
        for a, b in sorted(gaps) + [(x1, x1)]:
            if min(a, x1) > x: d.line([x * S, y * S, min(a, x1) * S, (y + .0) * S], fill=c if x > w - r or min(a, x1) <= l else colour + (255,), width=int(t * S))
            x = max(x, b)
    # chipped long edges
    for side in (0, 1):
        k = smooth(rng, w, 6) * 1.2 + smooth(rng, w, 2) * .8
        for x in range(w):
            f = min(1, abs(x - l) / 12, abs(x - w + r) / 12); y = 2.6 + max(0, k[x]) * f
            d.rectangle([x * S, 0 if side == 0 else (h - y) * S, (x + 1) * S - 1, y * S if side == 0 else h * S], fill=(0, 0, 0, 0))
    lay = canvas(w, h)
    hatch(lay, lambda x, y: max(0, (x - w + r) / r) * .9 * (.4 + .6 * y / h), scars + (255,), seed + 1, 58, 5, 1.9)
    a = np.array(lay); a[..., 3] = np.minimum(a[..., 3], np.array(im)[..., 3]); im = Image.alpha_composite(im, Image.fromarray(a)); d = ImageDraw.Draw(im)
    splat(d, w - tail * .5, h / 2, tail * .6, 22, colour + (255,), seed, 1.6)
    save(im, name)

def bez(p, n=160):
    out = []
    for k in range(0, len(p) - 1, 3):
        a, b, c, e = p[k:k + 4]
        for i in range(n):
            t = i / n; out.append(tuple((1 - t) ** 3 * a[j] + 3 * (1 - t) ** 2 * t * b[j] + 3 * (1 - t) * t * t * c[j] + t ** 3 * e[j] for j in (0, 1)))
    return out

def hose(d, pts, width, tone, seed, ribs=0):
    rng = random.Random(seed); n = len(pts)
    def run(w, c, off=0.0):
        for i in range(n - 1):
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]; L = math.hypot(x1 - x0, y1 - y0) or 1; ox, oy = -(y1 - y0) / L * off, (x1 - x0) / L * off; m = max(1, int(L * 1.6))
            for j in range(m):
                x, y = x0 + (x1 - x0) * j / m + ox, y0 + (y1 - y0) * j / m + oy; r = w / 2; d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=c)
    run(width + 4.4, INK); run(width, tuple(int(v * .5) for v in tone)); run(width * .56, tone, width * .17); run(max(.7, width * .13), tuple(min(255, int(v * 1.5)) for v in tone), width * .27)
    if ribs:
        acc = 0
        for i in range(1, n):
            (x0, y0), (x1, y1) = pts[i - 1], pts[i]; L = math.hypot(x1 - x0, y1 - y0); acc += L
            if acc > ribs * rng.uniform(.8, 1.2) and L:
                acc = 0; nx, ny = -(y1 - y0) / L, (x1 - x0) / L; r = width / 2 + .4; stroke(d, [(x1 - nx * r, y1 - ny * r), (x1 + nx * r, y1 + ny * r)], 1.5, INK, i, taper=False)

def cables(name, seed, flip):
    """what the machine is plugged into: runs up out of the floor and into its side"""
    w, h = 96, 560; im = canvas(w, h); d = ImageDraw.Draw(im); M, P, R = (86, 70, 84), (60, 46, 62), (150, 34, 54); f = (lambda p: [(w - x, y) for x, y in p]) if flip else (lambda p: p)
    if not flip: runs = [([(16, 566), (-6, 470), (44, 410), (30, 318), (18, 236), (40, 196), (98, 204)], 11, M, 5), ([(44, 566), (62, 500), (22, 452), (46, 380), (66, 330), (62, 292), (98, 296)], 7, R, 0), ([(70, 566), (84, 520), (54, 470), (70, 430), (78, 404), (86, 394), (98, 392)], 13, P, 6), ([(30, 566), (30, 520), (70, 300), (52, 250), (36, 170), (66, 96), (98, 110)], 3.4, M, 0)]
    else: runs = [([(24, 566), (4, 500), (50, 450), (34, 372), (20, 300), (48, 262), (98, 268)], 13, P, 6), ([(58, 566), (74, 510), (30, 470), (52, 408), (68, 366), (70, 350), (98, 348)], 8, M, 5), ([(40, 566), (18, 440), (64, 260), (44, 200), (28, 140), (60, 128), (98, 140)], 3.6, R, 0)]
    for i, (p, wd, c, rb) in enumerate(runs):
        hose(d, bez(f(p)), wd, c, seed + i, rb); x, y = f(p)[-1]; dx = 1 if flip else -1; bw = wd * .75 + 3
        d.polygon([((x) * S, (y - bw) * S), ((x + dx * 15) * S, (y - bw + 2) * S), ((x + dx * 15) * S, (y + bw - 2) * S), (x * S, (y + bw) * S)], fill=INK); d.polygon([((x) * S, (y - bw + 2.4) * S), ((x + dx * 12.5) * S, (y - bw + 4) * S), ((x + dx * 12.5) * S, (y + bw - 4) * S), (x * S, (y + bw - 2.4) * S)], fill=(92, 75, 90))
        for q in (4, 8): stroke(d, [(x + dx * q, y - bw + 3), (x + dx * q, y + bw - 3)], 1.3, INK, seed + q)
    save(im, name)

def slab(name, seed, tones, edge, shade):
    """a small plate for buttons, tiles and cards; it repeats both ways"""
    w, h = 200, 160; still = [("x", 40), ("x", w - 40), ("y", 30), ("y", h - 30)]
    pts = [(3, 12), (12, 3), (w - 3, 3), (w - 3, h - 15), (w - 15, h - 3), (3, h - 3)]; p = ragged(pts, 1.3, seed, still, .05)
    im = body(w, h, p, seed + 1, tones, 40, 30, w - 80, h - 60, 40); m = mask(im, p); lay = canvas(w, h)
    hatch(lay, lambda x, y: max(0, 1 - math.hypot(x - w, y - h) / 44) * 1.05, shade, seed + 2, 48, 5, 2.4)
    hatch(lay, lambda x, y: max(0, 1 - math.hypot((x - 2) * 1.3, y - h) / 26) * .7, shade, seed + 3, 48, 5, 1.8)
    im = Image.alpha_composite(im, inside(lay, m)); outline(im, p, 4.6, seed + 4, still); d = ImageDraw.Draw(im); y = 6.6
    if edge:
        stroke(d, [(15, y), (40, y)], 1.7, edge, seed + 5, dry=.25); stroke(d, [(w - 40, y), (w - 8, y)], 1.7, edge, seed + 6, dry=.4); d.rectangle([39 * S, (y - .7) * S, (w - 39) * S, (y + .7) * S], fill=edge)
        stroke(d, [(6.6, 14), (6.6, 30)], 1.6, edge, seed + 7, dry=.2)
    save(im, name)

def disc(name, seed, tones, edge, shade, marks=False):
    """a round plate, for clock faces, suns and gauges; with marks it is a dial"""
    w = 240; c = w / 2; r = c - 8; pts = [(c + r * math.cos(k / 40 * math.tau), c + r * math.sin(k / 40 * math.tau)) for k in range(40)]
    p = ragged(pts, 1.5, seed, (), .03); im = body(w, w, p, seed + 1, tones, cell=60); m = mask(im, p); lay = canvas(w, w)
    hatch(lay, lambda x, y: max(0, (math.hypot(x - c + 16, y - c + 16) - r * .84) / (r * .3)) * .95, shade, seed + 2, 48, 6, 2.8)
    im = Image.alpha_composite(im, inside(lay, m)); d = ImageDraw.Draw(im); arc = lambda q, a, b: [(c + q * math.cos(a + (b - a) * k / 30), c + q * math.sin(a + (b - a) * k / 30)) for k in range(31)]
    if edge: stroke(d, arc(r - 7, 2.7, 5.2), 2.6, edge, seed + 3, dry=.2)
    if marks:
        for k in range(12):
            a = k / 12 * math.tau; q = k % 3 == 0; u, v = r - (30 if q else 22), r - 12
            stroke(d, [(c + u * math.cos(a), c + u * math.sin(a)), (c + v * math.cos(a), c + v * math.sin(a))], 7 if q else 3.6, BONE + (255,) if q else (138, 120, 134, 255), seed + 10 + k, dry=.05, taper=False)
    outline(im, p, 7, seed + 4, ()); save(im, name)

def tile():
    w = 112; pts = [(8, 20), (20, 8), (w - 8, 7), (w - 7, w - 24), (w - 24, w - 8), (8, w - 8)]; p = ragged(pts, 1.8, 21, (), .05); im = body(w, w, p, 22, [(33, 25, 32), (43, 33, 41), (52, 40, 50)], cell=60); m = mask(im, p); lay = canvas(w, w)
    hatch(lay, lambda x, y: max(0, 1 - math.hypot(x - w, y - w) / 74) * 1.1, INK + (255,), 23, 48, 7, 3.6); im = Image.alpha_composite(im, inside(lay, m)); d = ImageDraw.Draw(im); q = inset(pts, 8)
    for i, (u, v) in enumerate(list(zip(q, q[1:] + q[:1]))[:2] + [(q[5], q[0])]): stroke(d, [u, v], 3, (132, 112, 128, 255), 30 + i, dry=.18)
    outline(im, p, 8.5, 24, ()); save(im, "tile.png")

def art():
    """the figure standing in the dark behind the results"""
    im = Image.open(PIC).convert("RGB"); W, H = im.size; cw = int(H * .93); x = int(W * .305); im = im.crop((x, 0, x + cw, H)).resize((484, 520), Image.LANCZOS)
    a = np.asarray(ImageEnhance.Contrast(im).enhance(1.12)).astype(float); h, w = a.shape[:2]; xx, yy = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h))
    k = np.clip((xx - .2) / .5, 0, 1) * np.clip((yy - .04) / .2, 0, 1) * np.clip((1 - yy) / .16, .0, 1) * np.clip((1 - xx) / .05, 0, 1); g = a.mean(2, keepdims=True); a = g * .25 + a * .75
    alpha = (k * 158).astype("uint8"); Image.fromarray(np.dstack([a.clip(0, 255).astype("uint8"), alpha])).save(os.path.join(OUT, "figure.png"), optimize=True)

os.makedirs(OUT, exist_ok=True)
panel()
plate("plate-a.png", 101, [(5, 20), (18, 5), (195, 5), (195, 38), (180, 53), (5, 53)])
plate("plate-b.png", 131, [(5, 5), (194, 5), (194, 53), (150, 53), (144, 47), (60, 47), (54, 53), (20, 53), (5, 40)])
plate("plate-c.png", 161, [(20, 5), (52, 5), (58, 10), (195, 10), (195, 53), (5, 53), (5, 22)])
plate("rail.png", 191, [(6, 26), (24, 6), (92, 6), (100, 13), (340, 13), (348, 6), (434, 6), (434, 80), (414, 100), (6, 100)], 440, 106, 110, 110, DARK)
plate("field.png", 221, [(5, 5), (494, 5), (494, 60), (476, 77), (5, 77)], 500, 82, 60, 60, [(10, 7, 11), (14, 10, 15), (12, 8, 13)])
paint("strip.png", 420, 80, 60, 230, RED, 7, 150)
paint("tag.png", 130, 60, 40, 50, YEL, 9, 24, 10)
slab("slab-d.png", 401, [(36, 28, 35), (36, 28, 35), (37, 28, 35)], (96, 79, 93, 255), INK + (255,))
slab("slab-y.png", 431, [(227, 210, 46), (221, 203, 42), (230, 214, 56), (224, 207, 44)], (247, 238, 130, 255), (92, 80, 14, 255))
slab("slab-r.png", 461, [(168, 34, 56), (160, 31, 52), (175, 38, 60), (165, 33, 55)], (222, 86, 98, 255), (66, 10, 22, 255))
disc("disc-d.png", 501, [(35, 27, 34), (43, 33, 41), (39, 30, 38)], (96, 79, 93, 255), INK + (255,))
disc("disc-y.png", 531, [(227, 210, 46), (214, 196, 38), (232, 216, 60)], (250, 242, 150, 255), (92, 80, 14, 255))
disc("disc-r.png", 561, [(168, 34, 56), (152, 28, 48), (178, 40, 62)], (222, 86, 98, 255), (66, 10, 22, 255))
disc("dial.png", 591, [(20, 15, 21), (26, 19, 26), (22, 17, 23)], (96, 79, 93, 255), INK + (255,), True)
cables("cables-l.png", 300, False); cables("cables-r.png", 340, True); tile()
if PIC: art()
