#!/usr/bin/env python3
"""Genera una icona originale di PDF Suite verde petrolio in PNG e ICO multi-formato."""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent
S = 1024
px = lambda n: round(n * S / 256)

im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)

# Sfondo verde petrolio e bordo, coerenti con lo stile dell'app.
d.rounded_rectangle((0, 0, S - 1, S - 1), radius=px(50), fill="#147B73")
d.rounded_rectangle((px(13), px(13), px(243), px(243)),
                    radius=px(41), outline="#2A988A", width=px(4))

# Due fogli sovrapposti con angolo ripiegato.
d.rounded_rectangle((px(49), px(62), px(174), px(203)),
                    radius=px(13), fill="#B8E9DD")
d.rounded_rectangle((px(59), px(53), px(184), px(199)),
                    radius=px(13), fill="#D6F2EA")
d.rounded_rectangle((px(78), px(42), px(199), px(213)),
                    radius=px(14), fill="#FFFFFF")
d.polygon([(px(159), px(42)), (px(199), px(82)), (px(159), px(82))],
          fill="#A4DED0")
d.line([(px(159), px(43)), (px(159), px(82)), (px(198), px(82))],
       fill="#70B5A4", width=px(4))

for y, length in [(113, 73), (135, 70), (157, 51)]:
    d.rounded_rectangle((px(101), px(y), px(101 + length), px(y + 8)),
                        radius=px(4), fill="#147B73")

d.rounded_rectangle((px(101), px(181), px(177), px(191)),
                    radius=px(4), fill="#31A194")
d.rectangle((px(137), px(180), px(141), px(193)), fill="#FFFFFF")

im.resize((256, 256), Image.Resampling.LANCZOS).save(
    OUT / "icon.png", optimize=True
)
im.save(OUT / "icon.ico", format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
               (64, 64), (128, 128), (256, 256)])

with Image.open(OUT / "icon.ico") as icon:
    sizes = icon.info.get("sizes", set())
    assert (256, 256) in sizes and (32, 32) in sizes
    print("PDF Suite icon - formati generati:", sorted(sizes))
