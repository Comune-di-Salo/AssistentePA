#!/usr/bin/env python3
"""Genera le icone originali di PDF Suite (verde petrolio Stabile + arancione Beta) in PNG e ICO."""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent
S = 1024
px = lambda n: round(n * S / 256)

THEMES = {
    "icon": {
        "bg": "#147B73",
        "border": "#2A988A",
        "back1": "#B8E9DD",
        "back2": "#D6F2EA",
        "fold": "#A4DED0",
        "fold_line": "#70B5A4",
        "lines": "#147B73",
        "accent": "#31A194",
    },
    "icon_beta": {
        "bg": "#D97706",
        "border": "#F59E0B",
        "back1": "#FDE68A",
        "back2": "#FEF3C7",
        "fold": "#FCD34D",
        "fold_line": "#D97706",
        "lines": "#B45309",
        "accent": "#EA580C",
    },
}


def build_icon(stem: str, palette: dict) -> None:
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    d.rounded_rectangle((0, 0, S - 1, S - 1), radius=px(50), fill=palette["bg"])
    d.rounded_rectangle((px(13), px(13), px(243), px(243)),
                        radius=px(41), outline=palette["border"], width=px(4))

    d.rounded_rectangle((px(49), px(62), px(174), px(203)),
                        radius=px(13), fill=palette["back1"])
    d.rounded_rectangle((px(59), px(53), px(184), px(199)),
                        radius=px(13), fill=palette["back2"])
    d.rounded_rectangle((px(78), px(42), px(199), px(213)),
                        radius=px(14), fill="#FFFFFF")
    d.polygon([(px(159), px(42)), (px(199), px(82)), (px(159), px(82))],
              fill=palette["fold"])
    d.line([(px(159), px(43)), (px(159), px(82)), (px(198), px(82))],
           fill=palette["fold_line"], width=px(4))

    for y, length in [(113, 73), (135, 70), (157, 51)]:
        d.rounded_rectangle((px(101), px(y), px(101 + length), px(y + 8)),
                            radius=px(4), fill=palette["lines"])

    d.rounded_rectangle((px(101), px(181), px(177), px(191)),
                        radius=px(4), fill=palette["accent"])
    d.rectangle((px(137), px(180), px(141), px(193)), fill="#FFFFFF")

    im.resize((256, 256), Image.Resampling.LANCZOS).save(
        OUT / f"{stem}.png", optimize=True
    )
    im.save(OUT / f"{stem}.ico", format="ICO",
            sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                   (64, 64), (128, 128), (256, 256)])

    with Image.open(OUT / f"{stem}.ico") as icon:
        sizes = icon.info.get("sizes", set())
        assert (256, 256) in sizes and (32, 32) in sizes
        print(f"PDF Suite {stem} - formati generati:", sorted(sizes))


for name, colors in THEMES.items():
    build_icon(name, colors)
