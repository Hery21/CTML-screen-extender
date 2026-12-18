"""The app icon, from CTML-icon.webp: grey while waiting, full colour when connected,
a red dot on error.

Run directly to write app.ico (used by the shortcuts and installer) and app_preview.png.
"""

from __future__ import annotations

import functools
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
STATES = ("waiting", "connected", "error")


@functools.cache
def _art() -> Image.Image:
    """The artwork cropped to what is visible and squared, so it fills the tray slot."""
    img = Image.open(os.path.join(HERE, "CTML-icon.webp")).convert("RGBA")
    img = img.crop(img.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox())
    square = Image.new("RGBA", (max(img.size),) * 2, (0, 0, 0, 0))
    square.paste(img, ((square.width - img.width) // 2, (square.height - img.height) // 2))
    return square


def draw(state: str = "connected", size: int = 64) -> Image.Image:
    img = _art().resize((size, size), Image.LANCZOS)
    if state == "waiting":
        img = img.convert("LA").convert("RGBA")
    elif state == "error":
        ImageDraw.Draw(img).ellipse((size * 5 // 8, size * 5 // 8, size - 1, size - 1), fill=(220, 40, 40))
    return img


if __name__ == "__main__":
    draw("connected", 256).save(os.path.join(HERE, "app.ico"),
                                sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
    strip = Image.new("RGBA", (3 * 136, 136), (255, 255, 255, 255))
    for i, state in enumerate(STATES):
        strip.alpha_composite(draw(state, 128), (i * 136 + 4, 4))
    strip.save(os.path.join(HERE, "app_preview.png"))
    print("wrote app.ico and app_preview.png")
