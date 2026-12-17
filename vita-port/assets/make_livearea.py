from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

NAVY_TOP = (13, 19, 37)
NAVY_BOTTOM = (20, 33, 56)
PALETTE = {
    "cyan": (71, 190, 226),
    "blue": (93, 125, 225),
    "mint": (76, 195, 160),
    "amber": (235, 166, 75),
    "violet": (157, 121, 218),
}


def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def gradient(size, top=NAVY_TOP, bottom=NAVY_BOTTOM):
    width, height = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        draw.line((0, y, width, y), fill=color)
    return image


def draw_tile(draw, x, y, size, color, radius):
    x, y, size = int(x), int(y), int(size)
    r = max(2, int(radius))
    shadow = tuple(max(0, int(channel * 0.42)) for channel in color)
    edge = tuple(min(255, int(channel * 1.12 + 15)) for channel in color)
    draw.rounded_rectangle((x + 1, y + 3, x + size, y + size + 2),
                           radius=r, fill=(5, 9, 20))
    draw.rounded_rectangle((x, y, x + size - 1, y + size - 1),
                           radius=r, fill=shadow)
    draw.rounded_rectangle((x + 1, y + 1, x + size - 2, y + size - 3),
                           radius=r, fill=color, outline=edge, width=1)
    inset = max(2, size // 13)
    highlight = tuple(min(255, int(c * 1.22 + 16)) for c in color)
    draw.line((x + inset, y + 3, x + size - inset - 1, y + 3),
              fill=highlight, width=1)


def main_icon():
    # Full-bleed square artwork. The block cluster uses almost the entire
    # canvas, with no inset frame or tiny monogram.
    size = 128
    image = gradient((size, size), (15, 23, 42), (10, 17, 33))
    draw = ImageDraw.Draw(image)
    for x in range(0, size, 16):
        draw.line((x, 0, x, size), fill=(20, 31, 51), width=1)
    for y in range(0, size, 16):
        draw.line((0, y, size, y), fill=(20, 31, 51), width=1)

    cell, gap, origin = 28, 2, 5
    pattern = [
        (1, 0, "cyan"), (2, 0, "cyan"),
        (0, 1, "amber"), (1, 1, "cyan"), (2, 1, "blue"), (3, 1, "blue"),
        (0, 2, "amber"), (1, 2, "amber"), (2, 2, "violet"), (3, 2, "violet"),
        (1, 3, "mint"), (2, 3, "mint"),
    ]
    for col, row, shade in pattern:
        x = origin + col * (cell + gap)
        y = origin + row * (cell + gap)
        draw_tile(draw, x, y, cell, PALETTE[shade], 4)
    image = image.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    image.save(OUT / "icon0.png", optimize=True)


def hero(size, with_title=True):
    width, height = size
    image = gradient(size)
    draw = ImageDraw.Draw(image)

    # A quiet board grid gives the composition context without visual noise.
    board_x, board_y = int(width * 0.59), int(height * 0.13)
    board_w, board_h = int(width * 0.34), int(height * 0.76)
    step_x, step_y = max(18, board_w // 7), max(18, board_h // 7)
    for x in range(board_x, board_x + board_w + 1, step_x):
        draw.line((x, board_y, x, board_y + board_h), fill=(29, 43, 68), width=1)
    for y in range(board_y, board_y + board_h + 1, step_y):
        draw.line((board_x, y, board_x + board_w, y), fill=(29, 43, 68), width=1)

    # A single connected arrangement reads as falling-block gameplay, not
    # scattered floating cubes or decorative effects.
    unit = int(min(width / 13.2, height / 7.2))
    gap = max(3, unit // 14)
    block_w = unit - gap
    origin_x = int(width * 0.60)
    origin_y = int(height * 0.19)
    arrangement = [
        (1, 0, "cyan"), (2, 0, "cyan"),
        (0, 1, "amber"), (1, 1, "cyan"), (2, 1, "blue"),
        (0, 2, "amber"), (1, 2, "amber"), (2, 2, "violet"), (3, 2, "violet"),
        (1, 3, "mint"), (2, 3, "mint"), (3, 3, "violet"),
    ]
    for col, row, shade in arrangement:
        x = origin_x + col * unit
        y = origin_y + row * unit
        draw_tile(draw, x, y, block_w, PALETTE[shade], max(5, unit // 10))

    if with_title:
        title_size = max(28, int(height * 0.09))
        title_font = font(FONT_BOLD, title_size)
        title_x = int(width * 0.075)
        title_y = int(height * 0.30)
        draw.text((title_x + 2, title_y + 3), "ARCADEBLOCK",
                  font=title_font, fill=(3, 8, 17))
        draw.text((title_x, title_y), "ARCADEBLOCK",
                  font=title_font, fill=(240, 245, 250))
        draw.rounded_rectangle(
            (title_x, title_y + title_size + int(height * 0.035),
             title_x + int(width * 0.18), title_y + title_size + int(height * 0.05)),
            radius=3, fill=PALETTE["cyan"]
        )
    return image


def main():
    main_icon()
    hero((840, 500), True).quantize(
        colors=256, method=Image.Quantize.MEDIANCUT
    ).save(OUT / "bg0.png", optimize=True)
    hero((280, 158), False).quantize(
        colors=256, method=Image.Quantize.MEDIANCUT
    ).save(OUT / "startup.png", optimize=True)
    hero((960, 544), True).quantize(
        colors=256, method=Image.Quantize.MEDIANCUT
    ).save(OUT / "pic0.png", optimize=True)

    xml = '''<?xml version="1.0" encoding="utf-8"?>
<livearea style="a1" format-ver="01.00" content-rev="1">
  <livearea-background><image>bg0.png</image></livearea-background>
  <gate><startup-image>startup.png</startup-image></gate>
</livearea>
'''
    (OUT / "template.xml").write_text(xml, encoding="utf-8")


if __name__ == "__main__":
    main()
