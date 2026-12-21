#!/usr/bin/env python3
"""Cut the generated art sheets in art/source/ into transparent, palette-snapped PNGs in Resources/art/.

The sheets are AI-generated and a little soft, so every pixel is snapped to the app's palette and the
background is keyed out. Mascot frames are aligned by the small monitor's right-bottom corner so the
character does not jump between frames. Run: python3 -I tools/slice_art.py
"""
import os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
SRC = os.path.join(ROOT, "art", "source")
OUT = os.path.join(ROOT, "Resources", "art")

PLUM, CREAM, LAV, TEAL, ORANGE = (0x3A, 0x2A, 0x48), (0xE8, 0xD0, 0xB0), (0xB8, 0xA0, 0xE0), (0x98, 0xD4, 0xD0), (0xF2, 0xA6, 0x5A)
PALETTE = [PLUM, CREAM, LAV, TEAL, ORANGE]

# (x0, x1, y0, y1, frames, name): the inside of each row's box on sheet-all, cut into equal cells.
MASCOT = [(13, 1523, 157, 271, 6, "plug"), (13, 522, 295, 444, 2, "ok"),
          (553, 1122, 295, 444, 2, "lost"), (1156, 1522, 295, 444, 1, "busy")]
# the gesture sheet is 4 columns by 3 rows
GESTURES = ["tap", "drag", "hold"]
WORDMARK = (910, 616, 1522, 732)  # left, top, right, bottom on sheet-all


def is_background(px):
    r, g, b = px
    return min(r, g, b) >= 228 and max(r, g, b) - min(r, g, b) < 24  # white or pale lavender-white


def snap(img):
    """RGB -> RGBA with the background transparent and every other pixel on the palette."""
    out = Image.new("RGBA", img.size)
    src, dst = img.load(), out.load()
    for y in range(img.height):
        for x in range(img.width):
            p = src[x, y]
            if is_background(p):
                continue
            c = min(PALETTE, key=lambda q: sum((a - b) ** 2 for a, b in zip(p, q)))
            dst[x, y] = c + (255,)
    return despeckle(out)


def despeckle(img):
    """Drop what blurred edges leave behind: cream touching the background (real cream is enclosed by
    the plum outline) and pixels with no neighbour at all."""
    px = img.load()
    for _ in range(2):
        drop = []
        for y in range(img.height):
            for x in range(img.width):
                if px[x, y][3] == 0:
                    continue
                near = [px[nx, ny] for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                        if 0 <= nx < img.width and 0 <= ny < img.height]
                bare = sum(1 for n in near if n[3] == 0) + (4 - len(near))
                around = sum(1 for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy)
                             and 0 <= x + dx < img.width and 0 <= y + dy < img.height and px[x + dx, y + dy][3])
                if (px[x, y][:3] == CREAM and bare) or around == 0:
                    drop.append((x, y))
        for x, y in drop:
            px[x, y] = (0, 0, 0, 0)
    return img


def bbox(img, band=None):
    """Tight box of the opaque pixels, optionally only in the bottom `band` fraction of the cell."""
    a = img.getchannel("A")
    if band:
        a = a.crop((0, int(img.height * (1 - band)), img.width, img.height))
        box = a.getbbox()
        return box and (box[0], 0, box[2], img.height)
    return a.getbbox()


def sheet(name):
    img = Image.open(os.path.join(SRC, name))
    flat = Image.new("RGBA", img.size, (255, 255, 255, 255))
    flat.alpha_composite(img.convert("RGBA"))  # the sheet is slightly transparent
    return flat.convert("RGB")


def save(img, name):
    os.makedirs(OUT, exist_ok=True)
    img.save(os.path.join(OUT, name + ".png"))


# The idle strip was redrawn so that both faces look together; it is drawn about 2.3x larger than the
# rest of the sheet, so it is scaled down to match.
IDLE_CELLS = [(0, 385), (385, 770), (770, 1155), (1155, 1536)]  # x ranges of its 4 frames
IDLE_Y = (340, 700)
IDLE_SCALE = 0.44


def idle_frames(sheet_idle):
    frames = []
    for i, (x0, x1) in enumerate(IDLE_CELLS):
        cell = sheet_idle.crop((x0, IDLE_Y[0], x1, IDLE_Y[1]))
        cell = cell.resize((round(cell.width * IDLE_SCALE), round(cell.height * IDLE_SCALE)), Image.BOX)
        frames.append((f"mascot-idle-{i}", snap(cell)))
    return frames


def mascot_frames(sheet_all, sheet_idle):
    frames = idle_frames(sheet_idle)  # (name, snapped cell)
    for x0, x1, y0, y1, count, name in MASCOT:
        width = (x1 - x0) / count
        for i in range(count):
            cell = sheet_all.crop((round(x0 + i * width), y0, round(x0 + (i + 1) * width), y1))
            frames.append((f"mascot-{name}-{i}", snap(cell)))
    # anchor: the monitor's right edge (bottom 40% of the cell, below any speech bubble) and the bottom edge
    boxes = [(bbox(cell), bbox(cell, 0.4)[2]) for _, cell in frames]  # (content box, anchor x)
    left = max(anchor - box[0] for box, anchor in boxes)
    over = max(box[2] - anchor for box, anchor in boxes)  # the speech bubble sticks out past the monitor
    top = max(box[3] - box[1] for box, _ in boxes)
    canvas = (left + over, top)
    for (name, cell), (box, anchor) in zip(frames, boxes):
        out = Image.new("RGBA", canvas)
        out.alpha_composite(cell, (left - anchor, top - box[3]))
        save(out, name)
    return canvas


def gesture_frames(sheet_g):
    cw, ch = sheet_g.width // 4, sheet_g.height // 3
    for row, name in enumerate(GESTURES):
        cells = [snap(sheet_g.crop((c * cw, row * ch, (c + 1) * cw, (row + 1) * ch))) for c in range(4)]
        union = None
        for cell in cells:
            box = cell.getchannel("A").getbbox()
            union = box if union is None else (min(union[0], box[0]), min(union[1], box[1]),
                                               max(union[2], box[2]), max(union[3], box[3]))
        for i, cell in enumerate(cells):
            save(cell.crop(union), f"gesture-{name}-{i}")


if __name__ == "__main__":
    all_sheet = sheet("sheet-all.webp")
    print("mascot canvas", mascot_frames(all_sheet, sheet("sheet-idle.webp")))
    gesture_frames(sheet("sheet-gestures.webp"))
    save(snap(all_sheet.crop(WORDMARK)), "wordmark")
    for n in sorted(os.listdir(OUT)):
        print(n, Image.open(os.path.join(OUT, n)).size)
