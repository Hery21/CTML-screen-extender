#!/usr/bin/env python3
"""Write the app icons into Resources/ from art/source/icon.webp.

The artwork fills the whole square: iOS rounds the corners itself and wants opaque icons.
"""
import os

from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
art = Image.open(os.path.join(ROOT, "art", "source", "icon.webp")).convert("RGB")
for name, px in (("Icon-76.png", 76), ("Icon-76@2x.png", 152), ("Icon-83.5@2x.png", 167),
                 ("Icon-60@2x.png", 120), ("Icon-60@3x.png", 180)):  # the last two are for the iPhone
    art.resize((px, px), Image.LANCZOS).save(os.path.join(ROOT, "Resources", name))
