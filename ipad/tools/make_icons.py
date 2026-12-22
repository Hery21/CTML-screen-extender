#!/usr/bin/env python3
"""Write the iPad app icons into Resources/ from the repository's CTML-icon.webp.

iOS rounds the corners itself and wants opaque icons, so the artwork goes on a flat background.
"""
import os
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
art = Image.open(os.path.join(ROOT, "..", "CTML-icon.webp")).convert("RGBA")
art = art.crop(art.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox())
side = round(max(art.size) * 1.2)  # margin, so the rounded corners do not clip the artwork
tile = Image.new("RGBA", (side, side), (238, 232, 250, 255))
tile.alpha_composite(art, ((side - art.width) // 2, (side - art.height) // 2))
for name, px in (("Icon-76.png", 76), ("Icon-76@2x.png", 152), ("Icon-83.5@2x.png", 167),
                 ("Icon-60@2x.png", 120), ("Icon-60@3x.png", 180)):  # the last two are for the iPhone
    tile.convert("RGB").resize((px, px), Image.LANCZOS).save(os.path.join(ROOT, "Resources", name))
