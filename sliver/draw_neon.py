#!/usr/bin/env python3
"""Draws the neon artwork, piece for piece the same sizes as draw.py's:
draw_neon.py <out dir> [picture for the launcher]
Corners carry the detail; the middle of every edge is a plain line, as it repeats."""
import math, os, random, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT, PIC = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
S = 4
BLACK, GLASS, STEEL = (2, 4, 10), (8, 9, 17), (15, 18, 31)
YEL, RED, CYAN, ICE = (252, 238, 10), (255, 0, 60), (0, 240, 255), (214, 244, 255)

def canvas(w, h): return Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
def save(im, name): im.resize((im.width // S, im.height // S), Image.LANCZOS).save(os.path.join(OUT, name), optimize=True)
def at(pts): return [(x * S, y * S) for x, y in pts]
def over(a, b): return Image.alpha_composite(a, b)
def cut(x0, y0, x1, y1, tl=0, tr=0, br=0, bl=0):
    """a box with its corners cut off at 45 degrees"""
    p = [(x0 + tl, y0), (x1 - tr, y0)] + ([(x1, y0 + tr)] if tr else []) + [(x1, y1 - br)] + ([(x1 - br, y1)] if br else []) + [(x0 + bl, y1)] + ([(x0, y1 - bl)] if bl else []) + ([(x0, y0 + tl)] if tl else [])
    return p
def filled(im, pts, colour, alpha=255):
    lay = Image.new("RGBA", im.size, colour + (0,)); ImageDraw.Draw(lay).polygon(at(pts), fill=colour + (alpha,)); return over(im, lay)
def lined(im, pts, colour, width=1.5, alpha=255, glow=0, power=.6, closed=True):
    """a thin tube of light: the line, and the light it throws"""
    p = at(pts) + (at(pts)[:1] if closed else [])
    if glow:
        lay = Image.new("RGBA", im.size, colour + (0,)); ImageDraw.Draw(lay).line(p, fill=colour + (255,), width=int(width * 2.2 * S), joint="curve")
        a = lay.getchannel("A").filter(ImageFilter.GaussianBlur(glow * S)).point(lambda v: int(min(255, v * power * 1.6))); lay.putalpha(a); im = over(im, lay)
    lay = Image.new("RGBA", im.size, colour + (0,)); ImageDraw.Draw(lay).line(p, fill=colour + (alpha,), width=int(width * S), joint="curve"); return over(im, lay)
def scan(im, pts, period=4, dark=26):
    """the screen it is shown on: every other line a shade darker"""
    w, h = im.size; m = Image.new("L", im.size, 0); ImageDraw.Draw(m).polygon(at(pts), fill=255); a = np.zeros((h, w), "uint8")
    yy = (np.arange(h) // S) % period; a[yy < period / 2] = dark
    lay = np.zeros((h, w, 4), "uint8"); lay[..., 3] = np.minimum(a, np.asarray(m)); return over(im, Image.fromarray(lay))
def bars(d, x, y, h, seed, colour, n=14):
    """a scrap of bar code"""
    r = random.Random(seed)
    for _ in range(n):
        w = r.choice((1, 1, 1.5, 2.5)); d.rectangle([x * S, y * S, (x + w) * S - 1, (y + h) * S], fill=colour); x += w + r.choice((1, 1.5, 2))
    return x
def ticks(d, x, y, n, colour, step=4, size=2):
    for i in range(n): d.rectangle([(x + i * step) * S, y * S, (x + i * step + size) * S, (y + size) * S], fill=colour)

def panel():
    # square cards stand 11 px inside the frame: a cut deeper than q would let them poke out
    w = h = 640; m = 7; q = 14; e = q + 30; p = cut(m, m, w - m, h - m, tr=q, bl=q); im = filled(canvas(w, h), p, GLASS, 247)
    # light falling in from two corners
    yy, xx = np.mgrid[0:h, 0:w]; a = np.zeros((h, w, 4), "float"); near = lambda cx, cy, r: np.clip(1 - np.hypot(xx - cx, yy - cy) / r, 0, 1) ** 2
    for c, k in ((RED, near(w - m, m, 118)), (CYAN, near(m, h - m, 118))): a[..., :3] += np.array(c) * k[..., None]; a[..., 3] += k * 70
    a[..., :3] /= np.maximum(near(w - m, m, 118) + near(m, h - m, 118), 1e-6)[..., None]
    wash = Image.fromarray(a.clip(0, 255).astype("uint8")).resize(im.size, Image.BILINEAR); mask = Image.new("L", im.size, 0); ImageDraw.Draw(mask).polygon(at(p), fill=255)
    wash.putalpha(Image.fromarray(np.minimum(np.asarray(wash.getchannel("A")), np.asarray(mask)))); im = over(im, wash); im = scan(im, p, 4, 30)
    im = lined(im, p, RED, 1.6, 255, glow=3, power=.55)
    # the cut corners are lit, the square ones bracketed
    im = lined(im, [(w - m - e, m), (w - m - q, m), (w - m, m + q), (w - m, m + e)], YEL, 3, 255, 2.5, .5, False)
    im = lined(im, [(m, h - m - e), (m, h - m - q), (m + q, h - m), (m + e, h - m)], CYAN, 3, 255, 2.5, .5, False)
    im = lined(im, [(m, m + 26), (m, m), (m + 26, m)], CYAN, 3, 255, 0, 0, False); im = lined(im, [(w - m, h - m - 26), (w - m, h - m), (w - m - 26, h - m)], YEL, 3, 255, 0, 0, False)
    d = ImageDraw.Draw(im); ticks(d, 48, m - 3, 5, RED + (255,), 6, 3); d.rectangle([84 * S, (m - 3) * S, 112 * S, m * S], fill=RED + (255,))
    bars(d, w - 104, h - m - 6, 3, 7, RED + (190,), 13)
    save(im, "panel.png")

def plate(name, w, h, m, cuts, line, lit, seed, k=1.0):
    """a strip of glass for the bar and the smaller frames"""
    p = cut(m, m, w - m, h - m, **cuts); im = scan(filled(canvas(w, h), p, GLASS, 246), p, 4, 26); im = lined(im, p, line, 2 * k, 215, 3.5, .4); d = ImageDraw.Draw(im)
    if cuts.get("br"): c = cuts["br"]; im = lined(im, [(w - m, h - m - c - 9), (w - m, h - m - c), (w - m - c, h - m), (w - m - c - 9, h - m)], lit, 3.2 * k, 255, 3, .5, False)
    if cuts.get("bl"): c = cuts["bl"]; im = lined(im, [(m, h - m - c - 9), (m, h - m - c), (m + c, h - m), (m + c + 9, h - m)], lit, 3.2 * k, 255, 3, .5, False)
    if cuts.get("tr"): c = cuts["tr"]; im = lined(im, [(w - m - c - 9, m), (w - m - c, m), (w - m, m + c), (w - m, m + c + 9)], lit, 3.2 * k, 255, 3, .5, False)
    if cuts.get("tl"): c = cuts["tl"]; im = lined(im, [(m, m + c + 9), (m, m + c), (m + c, m), (m + c + 9, m)], lit, 3.2 * k, 255, 3, .5, False)
    save(im, name)

def field():
    w, h = 500, 82; p = cut(5, 5, w - 5, h - 5, br=20); im = scan(filled(canvas(w, h), p, (5, 7, 14), 250), p, 4, 30); im = lined(im, p, (24, 104, 122), 2, 255, 0)
    im = lined(im, [(5, h - 22), (5, h - 5), (24, h - 5)], CYAN, 4, 255, 3, .5, False); im = lined(im, [(w - 25, h - 5), (w - 5, h - 25)], CYAN, 4, 255, 3, .5, False); save(im, "field.png")

def strip():
    """what is chosen: red light, breaking up towards its end"""
    w, h = 420, 80; im = canvas(w, h); lay = np.zeros((h, w, 4), "float"); r = np.random.default_rng(3); xx = np.arange(w)
    base = np.full(w, 255.0); base[190:] = 255 - 60 * ((xx[190:] - 190) / 230)
    for y in range(8, 72):
        row = r.random() if y % 5 == 0 or y == 8 else row; end = 400 - int(row ** 2 * 96) if y > 12 else 392; lay[y, 8:end, :3] = (196, 6, 48); lay[y, 8:end, 3] = base[8:end]
        if row > .55: lay[y, end:min(w - 6, end + 14), :3] = CYAN; lay[y, end:min(w - 6, end + 5), 3] = 230
        if y % 4 < 2: lay[y, 8:end, :3] *= .84
    lay[8:72, 8:15, :3] = YEL; lay[8:72, 8:15, 3] = 255; lay[8:10, 15:300, :3] = (255, 70, 110)
    im = Image.fromarray(lay.clip(0, 255).astype("uint8")).resize(im.size, Image.NEAREST); save(im, "strip.png")

def tag():
    w, h = 130, 60; p = cut(3, 3, w - 3, h - 3, br=16); im = filled(canvas(w, h), p, YEL); d = ImageDraw.Draw(im); im = scan(im, p, 4, 14); d = ImageDraw.Draw(im)
    d.rectangle([(w - 9) * S, 10 * S, (w - 6) * S, 30 * S], fill=BLACK + (230,)); save(im, "tag.png")

def slab(name, fill, line, lit, alpha=255):
    w, h = 200, 160; p = cut(4, 4, w - 4, h - 4, br=20); im = scan(filled(canvas(w, h), p, fill, alpha), p, 4, 16); im = lined(im, p, line, 2, 255)
    im = lined(im, [(w - 4, h - 34), (w - 4, h - 24), (w - 24, h - 4), (w - 34, h - 4)], lit, 3.6, 255, 0, 0, False); im = lined(im, [(4, 18), (4, 4), (18, 4)], lit, 3.6, 255, 0, 0, False); save(im, name)

def disc(name, fill, line, lit, marks=False):
    w = 240; c = w / 2; r = c - 9; im = canvas(w, w); ring = lambda q, a=0, b=360, n=72: [(c + q * math.cos(math.radians(a + (b - a) * i / n)), c + q * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)]
    im = scan(filled(im, ring(r), fill), ring(r), 4, 18); im = lined(im, ring(r), line, 3, 255, 3, .4)
    for a, b in ((200, 262), (20, 82)): im = lined(im, ring(r - 9, a, b, 30), lit, 4.5, 255, 0, 0, False)
    if marks:
        for k in range(12):
            a = math.radians(k * 30); q = k % 3 == 0; u, v = r - (32 if q else 24), r - 15; im = lined(im, [(c + u * math.cos(a), c + u * math.sin(a)), (c + v * math.cos(a), c + v * math.sin(a))], ICE if q else (70, 110, 130), 6 if q else 3, 255, 0, 0, False)
    save(im, name)

def tile():
    w = 112; p = cut(9, 9, w - 9, w - 9, br=17); im = scan(filled(canvas(w, w), p, (10, 13, 24)), p, 4, 30); im = lined(im, p, (22, 88, 106), 2.4, 255)
    im = lined(im, [(9, 27), (9, 9), (27, 9)], CYAN, 4.4, 255, 2.5, .5, False); im = lined(im, [(w - 9, w - 38), (w - 9, w - 26), (w - 26, w - 9), (w - 38, w - 9)], RED, 4.4, 255, 2.5, .5, False); save(im, "tile.png")

def traces(name, seed, flip):
    """in place of the cables: light running down to the edge"""
    w, h = 96, 560; im = canvas(w, h); r = random.Random(seed); y0 = 40
    for i, (x, c) in enumerate(((82, RED), (66, CYAN), (48, RED), (28, YEL))):
        top = y0 + i * 62 + r.randrange(20); mid = top + 60 + r.randrange(60); pts = [(w - 1, top), (x + 10, top), (x, top + 10), (x, mid)]
        if i % 2: pts += [(x - 9, mid + 9), (x - 9, h)]
        else: pts += [(x, h)]
        im = lined(im, pts, c, 1.7, 235, 4, .45, False); d = ImageDraw.Draw(im); qx, qy = pts[-2]; d.rectangle([(qx - 3) * S, (qy + 40) * S, (qx + 3) * S, (qy + 58) * S], fill=c + (255,))
        if i == 1: bars(d, 2, qy + 70, 6, seed, c + (200,), 9)
    if flip: im = im.transpose(Image.FLIP_LEFT_RIGHT)
    save(im, name)

def figure():
    """the same head, seen over a bad connection"""
    im = Image.open(PIC).convert("RGB"); W, H = im.size; cw = int(H * .93); x = int(W * .305); a = np.asarray(im.crop((x, 0, x + cw, H)).resize((484, 520), Image.LANCZOS)).astype(float) / 255
    h, w = a.shape[:2]; g = a @ [.3, .59, .11]; g = np.clip((g - .04) * 1.45, 0, 1); yellow = np.clip((np.minimum(a[..., 0], a[..., 1]) - a[..., 2] - .22) * 4, 0, 1)[..., None]
    stops = np.array([(3, 5, 14), (40, 6, 52), (190, 0, 82), (255, 60, 110), (150, 240, 255), (235, 252, 255)]) / 255; pos = [0, .22, .45, .62, .82, 1]
    o = np.stack([np.interp(g, pos, stops[:, i]) for i in range(3)], -1); o = o * (1 - yellow) + np.array(YEL) / 255 * yellow
    r = np.random.default_rng(12); y = 0
    while y < h:
        n = int(r.integers(4, 26)); s = int(r.normal(0, 12)) if r.random() < .3 else 0; o[y:y + n] = np.roll(o[y:y + n], s, 1); y += n
    o[..., 0] = np.roll(o[..., 0], -4, 1); o[..., 2] = np.roll(o[..., 2], 4, 1); o[np.arange(h) % 4 < 2] *= .74
    xx, yy = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h)); k = np.clip((xx - .2) / .5, 0, 1) * np.clip((yy - .04) / .2, 0, 1) * np.clip((1 - yy) / .16, 0, 1) * np.clip((1 - xx) / .05, 0, 1)
    Image.fromarray(np.dstack([(o.clip(0, 1) * 255).astype("uint8"), (k * 190).astype("uint8")])).save(os.path.join(OUT, "figure.png"), optimize=True)

panel(); field(); strip(); tag(); tile()
plate("rail.png", 440, 106, 8, dict(tr=15, bl=15), RED, YEL, 1)
plate("plate-a.png", 200, 58, 5, dict(br=14), (0, 168, 184), CYAN, 2); plate("plate-b.png", 200, 58, 5, dict(bl=14, br=14), (0, 168, 184), YEL, 3); plate("plate-c.png", 200, 58, 5, dict(tl=14), (0, 168, 184), RED, 4)
slab("slab-d.png", STEEL, (30, 58, 78), (0, 150, 168)); slab("slab-y.png", YEL, (255, 248, 150), (255, 255, 224)); slab("slab-r.png", (196, 6, 48), (255, 60, 100), ICE); slab("slab-c.png", (0, 196, 212), (150, 250, 255), (232, 255, 255))
disc("disc-d.png", (11, 14, 26), (0, 140, 156), RED); disc("disc-y.png", YEL, (255, 250, 170), BLACK); disc("disc-r.png", (196, 6, 48), (255, 70, 110), ICE); disc("disc-c.png", (0, 196, 212), (170, 250, 255), BLACK); disc("dial.png", (6, 8, 17), RED, CYAN, True)
traces("cables-l.png", 4, False); traces("cables-r.png", 9, True)
if PIC: figure()
