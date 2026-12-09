#!/usr/bin/env python3
"""Genera le icone originali di Assistente PA (stretta di mano: verde petrolio Stabile + arancione Beta) in PNG e ICO."""
from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent
# Supersampling 2x (2048 -> 1024 -> 256) per curve e tratti perfettamente antialiasati
BASE = 1024
SS = 2
S = BASE * SS

THEMES = {
    "icon": {
        "bg": "#147B73",
        "bg_bottom": "#0E5F59",
        "border": "#2FA597",
        "badge_glow": "#1D9389",
        "stroke": "#FFFFFF",
        "fill_soft": "#B8E9DD",
    },
    "icon_beta": {
        "bg": "#D97706",
        "bg_bottom": "#B45309",
        "border": "#FBBF24",
        "badge_glow": "#E58A17",
        "stroke": "#FFFFFF",
        "fill_soft": "#FDE68A",
    },
}


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _cubic_bezier(p0, p1, p2, p3, steps=48):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def _quad_bezier(p0, p1, p2, steps=36):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt**2) * p0[0] + 2 * mt * t * p1[0] + (t**2) * p2[0]
        y = (mt**2) * p0[1] + 2 * mt * t * p1[1] + (t**2) * p2[1]
        pts.append((x, y))
    return pts


def _draw_thick_polyline(draw: ImageDraw.ImageDraw, pts: list[tuple[float, float]], width: int, color: str) -> None:
    """Disegna una spezzata liscia con giunzioni e terminali arrotondati."""
    r = width / 2.0
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        draw.line([(x0, y0), (x1, y1)], fill=color, width=width)
        draw.ellipse((x0 - r, y0 - r, x0 + r, y0 + r), fill=color)
    if pts:
        xe, ye = pts[-1]
        draw.ellipse((xe - r, ye - r, xe + r, ye + r), fill=color)


def _draw_rotated_capsule(
    canvas: Image.Image,
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    angle_deg: float,
    fill: str,
    stroke: str,
    stroke_w: int,
) -> None:
    """Disegna un'ellisse/dito inclinato con bordo spesso nitido."""
    pad = int(max(rx, ry) * 2.4 + stroke_w * 2)
    box = Image.new("RGBA", (pad * 2, pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(box)
    d.ellipse((pad - rx, pad - ry, pad + rx, pad + ry), fill=fill, outline=stroke, width=stroke_w)
    rot = box.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=False)
    canvas.alpha_composite(rot, (int(round(cx - pad)), int(round(cy - pad))))


def _build_gradient_bg(palette: dict) -> Image.Image:
    """Sfondo quadrato arrotondato con leggero gradiente verticale e cornice luminosa."""
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    c_top = _hex_to_rgb(palette["bg"])
    c_bot = _hex_to_rgb(palette["bg_bottom"])
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / (S - 1)
        r = int(round(c_top[0] * (1 - t) + c_bot[0] * t))
        g = int(round(c_top[1] * (1 - t) + c_bot[1] * t))
        b = int(round(c_top[2] * (1 - t) + c_bot[2] * t))
        gd.line([(0, y), (S, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(mask)
    radius = round(S * 50 / 256)
    md.rounded_rectangle((0, 0, S - 1, S - 1), radius=radius, fill=255)
    im.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(im)
    inset = round(S * 13 / 256)
    d.rounded_rectangle(
        (inset, inset, S - 1 - inset, S - 1 - inset),
        radius=round(S * 41 / 256),
        outline=palette["border"],
        width=round(S * 4.5 / 256),
    )
    return im


def _draw_handshake(im: Image.Image, palette: dict) -> None:
    """Disegna l'icona a due mani che si stringono centrata nel badge (coordinate normalizzate 0..256)."""
    def pt(x: float, y: float) -> tuple[float, float]:
        return (x * S / 256.0, y * S / 256.0)

    sw = round(S * 10.0 / 256.0)
    stroke = palette["stroke"]
    bg = palette["bg"]

    d = ImageDraw.Draw(im)

    # 1) Linea superiore polso sinistro -> incontro dita in alto
    left_top = _quad_bezier(pt(38, 86), pt(74, 96), pt(121, 92))
    _draw_thick_polyline(d, left_top, sw, stroke)

    # 2) Linea inferiore polso sinistro fino alla prima nocca
    left_bottom = [pt(38, 144), pt(63, 148)]
    _draw_thick_polyline(d, left_bottom, sw, stroke)

    # 3) Mano destra in alto -> curva polso/dorso -> pollice che avvolge verso sinistra -> linea diagonale palmo
    right_top_and_thumb = (
        _quad_bezier(pt(218, 86), pt(196, 94), pt(180, 86))
        + _cubic_bezier(pt(180, 86), pt(158, 72), pt(136, 78), pt(118, 93))
        + _cubic_bezier(pt(118, 93), pt(94, 108), pt(84, 115), pt(91, 127))
        + _cubic_bezier(pt(91, 127), pt(99, 139), pt(116, 132), pt(134, 118))
        + [pt(134, 118), pt(174, 152)]
    )
    _draw_thick_polyline(d, right_top_and_thumb, sw, stroke)

    # 4) Linea inferiore polso destro fino all'attacco delle dita destre
    right_bottom = _quad_bezier(pt(218, 146), pt(194, 148), pt(174, 152))
    _draw_thick_polyline(d, right_bottom, sw, stroke)

    # 5) Profilo inferiore ondulato delle 3 dita della mano destra (curve continue e pulite)
    finger_r1 = _cubic_bezier(pt(174, 152), pt(182, 161), pt(168, 174), pt(156, 164))
    finger_r2 = _cubic_bezier(pt(156, 164), pt(165, 174), pt(151, 188), pt(139, 178))
    finger_r3 = _cubic_bezier(pt(139, 178), pt(147, 189), pt(133, 202), pt(120, 191))
    _draw_thick_polyline(d, finger_r1, sw, stroke)
    _draw_thick_polyline(d, finger_r2, sw, stroke)
    _draw_thick_polyline(d, finger_r3, sw, stroke)

    # 6) Le 4 dita/nocche ovali della mano sinistra in basso a sinistra
    knuckles = [
        (72.0, 150.0, 11.2, 16.2, -37),
        (86.5, 163.5, 11.2, 16.2, -37),
        (101.0, 177.0, 11.2, 16.2, -37),
        (115.5, 189.5, 11.2, 15.2, -37),
    ]
    for kx, ky, rx, ry, ang in knuckles:
        cx, cy = pt(kx, ky)
        _draw_rotated_capsule(
            im,
            cx,
            cy,
            rx * S / 256.0,
            ry * S / 256.0,
            ang,
            fill=bg,
            stroke=stroke,
            stroke_w=sw,
        )


def build_icon(stem: str, palette: dict) -> None:
    im = _build_gradient_bg(palette)
    _draw_handshake(im, palette)

    im_1024 = im.resize((BASE, BASE), Image.Resampling.LANCZOS)
    im_1024.resize((256, 256), Image.Resampling.LANCZOS).save(
        OUT / f"{stem}.png", optimize=True
    )
    im_1024.save(
        OUT / f"{stem}.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )

    with Image.open(OUT / f"{stem}.ico") as icon:
        sizes = icon.info.get("sizes", set())
        assert (256, 256) in sizes and (32, 32) in sizes
        print(f"Assistente PA {stem} - formati generati:", sorted(sizes))


if __name__ == "__main__":
    for name, colors in THEMES.items():
        build_icon(name, colors)
