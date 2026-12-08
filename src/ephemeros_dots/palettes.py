"""Ephemeros Dots palettes, color math and offline wallpaper rendering.

Four hand-tuned palettes drive every rendered dotfile (Hyprland, Niri,
Waybar, Fuzzel, SwayNC, Kitty, Wlogout and GTK).  Everything in this module
is deterministic and dependency-free: gradients, the accent-glow wallpaper
and all color variants are computed in pure Python, so the entire rice can
be regenerated fully offline with zero network access.
"""

from __future__ import annotations

import math
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

WALLPAPER_SIZE = (1920, 1080)


@dataclass(frozen=True)
class Palette:
    """Named palette: base background, foreground and two accents."""

    id: str
    label: str
    bg: str
    fg: str
    accent: str
    accent2: str
    is_light: bool = False


EDITORIAL_LIGHT = Palette(
    id="editorial-light",
    label="Editorial Light",
    bg="#f6f3ec",  # Warm Ivory
    fg="#1f2428",  # Deep Ink
    accent="#1e4fd6",  # Cobalt
    accent2="#b84a27",  # Terracotta
    is_light=True,
)

NORDIC_FROST = Palette(
    id="nordic-frost",
    label="Nordic Frost",
    bg="#161b22",  # Fjord Slate
    fg="#e5ecf4",  # Frost Mist
    accent="#6cc4e8",  # Glacier Cyan
    accent2="#8fa8d6",  # Periwinkle
)

TERRACOTTA_WARM = Palette(
    id="terracotta-warm",
    label="Terracotta Warm",
    bg="#1b1512",  # Espresso Umber
    fg="#f3e7dc",  # Parchment
    accent="#e06d44",  # Terracotta
    accent2="#ebb05d",  # Amber
)

MIDNIGHT_INDIGO = Palette(
    id="midnight-indigo",
    label="Midnight Indigo",
    bg="#0f1021",  # Midnight
    fg="#e8eaf8",  # Lavender
    accent="#7c74ff",  # Electric Indigo
    accent2="#4ad4c5",  # Mint
)

PALETTES: dict[str, Palette] = {
    p.id: p for p in (EDITORIAL_LIGHT, NORDIC_FROST, TERRACOTTA_WARM, MIDNIGHT_INDIGO)
}

# Shared look tokens (font, radius, gaps, blur, opacity).  Single source of
# truth for the rendered configs, the CLI and the Settings GUI widgets.
LOOK_DEFAULTS: dict = {
    "palette": NORDIC_FROST.id,
    "accent": "",
    "opacity": 0.92,
    "radius": 12,
    "gaps_in": 4,
    "gaps_out": 10,
    "border_size": 2,
    "blur": True,
    "font": "JetBrainsMono Nerd Font",
    "ui_font": "Inter",
    "wallpaper": "",
}


# ---------------------------------------------------------------------------
# Color helpers
# ---------------------------------------------------------------------------

def normalize_hex(value: str) -> str:
    """Return ``#rrggbb`` (lowercase) for ``#rgb``/``#rrggbb``/bare input."""
    v = str(value or "").strip()
    if not v:
        raise ValueError("empty hex color")
    if not v.startswith("#"):
        v = "#" + v
    body = v[1:]
    if len(body) == 3:
        body = "".join(ch * 2 for ch in body)
    if len(body) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in body):
        raise ValueError(f"invalid hex color: {value!r}")
    return "#" + body.lower()


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    h = normalize_hex(value)[1:]
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(r: float, g: float, b: float) -> str:
    def clamp(v: float) -> int:
        return 0 if v < 0 else 255 if v > 255 else int(round(v))

    return f"#{clamp(r):02x}{clamp(g):02x}{clamp(b):02x}"


def mix(c1: str, c2: str, t: float) -> str:
    """Linear blend of two hex colors, ``t`` in [0, 1]."""
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    t = max(0.0, min(1.0, float(t)))
    return rgb_to_hex(
        a[0] + (b[0] - a[0]) * t,
        a[1] + (b[1] - a[1]) * t,
        a[2] + (b[2] - a[2]) * t,
    )


def lighten(color: str, t: float) -> str:
    return mix(color, "#ffffff", t)


def darken(color: str, t: float) -> str:
    return mix(color, "#000000", t)


def luminance(color: str) -> float:
    r, g, b = hex_to_rgb(color)
    return (r * 299 + g * 587 + b * 114) / 1000.0


def contrast_fg(color: str) -> str:
    """Foreground hex that stays readable on top of *color*."""
    return "#1f2428" if luminance(color) > 140.0 else "#f6f3ec"


def _fmt_alpha(alpha: float) -> str:
    a = max(0.0, min(1.0, float(alpha)))
    text = f"{a:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def _alpha_hex(alpha: float) -> str:
    a = max(0.0, min(1.0, float(alpha)))
    return f"{int(round(a * 255)):02x}"


def with_alpha(color: str, alpha: float) -> str:
    """CSS ``rgba(r, g, b, a)`` string."""
    r, g, b = hex_to_rgb(color)
    return f"rgba({r}, {g}, {b}, {_fmt_alpha(alpha)})"


def hypr_rgba(color: str, alpha: float = 1.0) -> str:
    """Hyprland ``rgba(rrggbbAA)`` string."""
    return f"rgba({normalize_hex(color)[1:]}{_alpha_hex(alpha)})"


def kdl_hex(color: str, alpha: float | None = None) -> str:
    """Niri KDL hex color, ``#rrggbb`` or ``#rrggbbaa``."""
    body = normalize_hex(color)[1:]
    return f"#{body}" if alpha is None else f"#{body}{_alpha_hex(alpha)}"


def fuzzel_hex(color: str, alpha: float = 1.0) -> str:
    """Fuzzel ``rrggbbAA`` color (no leading ``#``)."""
    return f"{normalize_hex(color)[1:]}{_alpha_hex(alpha)}"


# ---------------------------------------------------------------------------
# Derived surface tokens
# ---------------------------------------------------------------------------

def surface(pal: Palette) -> str:
    return darken(pal.bg, 0.04) if pal.is_light else lighten(pal.bg, 0.05)


def surface2(pal: Palette) -> str:
    return darken(pal.bg, 0.08) if pal.is_light else lighten(pal.bg, 0.10)


def border_color(pal: Palette) -> str:
    return mix(pal.bg, pal.fg, 0.16)


def muted_fg(pal: Palette) -> str:
    return mix(pal.bg, pal.fg, 0.55)


def warning_color(pal: Palette) -> str:
    return mix("#d9a03c", pal.accent2, 0.15)


def critical_color(pal: Palette) -> str:
    return mix("#e0564a", pal.accent2, 0.15)


def success_color(pal: Palette) -> str:
    return mix("#57b06c", pal.accent, 0.15)


def ansi_colors(pal: Palette) -> list[str]:
    """16 ANSI colors harmonized with the palette (light/dark aware)."""
    if pal.is_light:
        low = [
            mix(pal.fg, "#000000", 0.15),  # 0 near-ink
            mix("#c0403a", pal.accent2, 0.20),  # 1 red
            mix("#3f8a54", pal.accent2, 0.20),  # 2 green
            mix("#b07d2e", pal.accent2, 0.20),  # 3 yellow
            mix(pal.accent, "#2c3e88", 0.15),  # 4 blue
            mix(pal.accent, pal.accent2, 0.45),  # 5 magenta
            mix("#2e8f96", pal.accent, 0.20),  # 6 cyan
            mix(pal.bg, "#808080", 0.55),  # 7 light gray
            mix(pal.bg, pal.fg, 0.30),  # 8 mid gray
        ]
        bright = [lighten(c, 0.10) for c in low[1:7]]
        return low + bright + [mix(pal.fg, "#ffffff", 0.15)]
    low = [
        lighten(pal.bg, 0.07),  # 0
        mix("#e0564a", pal.accent2, 0.18),  # 1 red
        mix("#54b06c", pal.accent2, 0.18),  # 2 green
        mix("#d9a03c", pal.accent2, 0.18),  # 3 yellow
        mix("#4a7fd6", pal.accent, 0.30),  # 4 blue
        mix(pal.accent, pal.accent2, 0.50),  # 5 magenta
        mix("#4dc0c8", pal.accent, 0.35),  # 6 cyan
        mix(pal.bg, pal.fg, 0.62),  # 7
        lighten(pal.bg, 0.18),  # 8
    ]
    bright = [lighten(c, 0.12) for c in low[1:7]]
    return low + bright + [pal.fg]


# ---------------------------------------------------------------------------
# Offline wallpaper: crisp SVG design + pure-Python PNG rasterizer
# ---------------------------------------------------------------------------

def wallpaper_svg(pal: Palette, size: tuple[int, int] = WALLPAPER_SIZE) -> str:
    """Crisp SVG form of the default wallpaper (design source of the PNG)."""
    w, h = int(size[0]), int(size[1])
    deep = darken(pal.bg, 0.5)
    tint = mix(pal.bg, pal.accent2, 0.16)
    glow = pal.accent
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <defs>
    <linearGradient id="base" x1="0%" y1="0%" x2="70%" y2="100%">
      <stop offset="0" stop-color="{deep}"/>
      <stop offset="1" stop-color="{tint}"/>
    </linearGradient>
    <radialGradient id="glow" cx="74%" cy="22%" r="55%">
      <stop offset="0" stop-color="{glow}" stop-opacity="0.32"/>
      <stop offset="1" stop-color="{glow}" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="{w}" height="{h}" fill="url(#base)"/>
  <rect width="{w}" height="{h}" fill="url(#glow)"/>
</svg>
"""


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def render_wallpaper_png(
    pal: Palette,
    path: str | Path,
    size: tuple[int, int] = WALLPAPER_SIZE,
) -> str:
    """Rasterize the gradient + accent-glow wallpaper to a PNG file.

    Pure stdlib (zlib + struct): no Pillow, no network, byte-deterministic.
    """
    w = max(int(size[0]), 2)
    h = max(int(size[1]), 2)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    deep = hex_to_rgb(darken(pal.bg, 0.5))
    tint = hex_to_rgb(mix(pal.bg, pal.accent2, 0.16))
    glow = hex_to_rgb(pal.accent)

    # Separable diagonal gradient: deep -> tint along (0.7, 1.0).
    kx, ky = 0.45, 0.55
    inv_w, inv_h = 1.0 / (w - 1), 1.0 / (h - 1)
    cx, cy = 0.74 * (w - 1), 0.22 * (h - 1)
    radius = 0.55 * max(w, h)

    px_r, px_g, px_b, dx2 = [], [], [], []
    for x in range(w):
        tx = x * inv_w
        px_r.append((tint[0] - deep[0]) * kx * tx)
        px_g.append((tint[1] - deep[1]) * kx * tx)
        px_b.append((tint[2] - deep[2]) * kx * tx)
        dx = (x - cx) / radius
        dx2.append(dx * dx)

    sqrt = math.sqrt
    rows = bytearray()
    for y in range(h):
        ty = y * inv_h
        sy_r = (tint[0] - deep[0]) * ky * ty
        sy_g = (tint[1] - deep[1]) * ky * ty
        sy_b = (tint[2] - deep[2]) * ky * ty
        dy = (y - cy) / radius
        dy2 = dy * dy
        row = bytearray(w * 3)
        pos = 0
        for x in range(w):
            r = deep[0] + px_r[x] + sy_r
            g = deep[1] + px_g[x] + sy_g
            b = deep[2] + px_b[x] + sy_b
            d = dx2[x] + dy2
            if d < 1.0:
                f = 1.0 - sqrt(d)
                f = f * f * 0.32
                r += (glow[0] - r) * f
                g += (glow[1] - g) * f
                b += (glow[2] - b) * f
            if r > 255.0:
                r = 255.0
            elif r < 0.0:
                r = 0.0
            if g > 255.0:
                g = 255.0
            elif g < 0.0:
                g = 0.0
            if b > 255.0:
                b = 255.0
            elif b < 0.0:
                b = 0.0
            row[pos] = int(r)
            row[pos + 1] = int(g)
            row[pos + 2] = int(b)
            pos += 3
        rows += b"\x00" + row

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(rows), 6))
        + _png_chunk(b"IEND", b"")
    )
    out.write_bytes(png)
    return str(out)
