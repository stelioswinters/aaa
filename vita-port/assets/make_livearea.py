from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"

NAVY_TOP = (13, 19, 37)
NAVY_BOTTOM = (20, 33, 56)
PALETTE = {
    "cyan": (71, 190, 226),
    "blue": (93, 125, 225),
    "mint": (76, 195, 160),
    "amber": (235, 166, 75),
    "violet": (157, 121, 218),
}

# One consistent 4x4 mark for the LiveArea artwork and the home-screen bubble.
# Each colored tetromino is a clean 2x2 group with identical cell dimensions.
LOGO_PATTERN = (
    (0, 0, "cyan"), (1, 0, "cyan"), (2, 0, "blue"), (3, 0, "blue"),
    (0, 1, "cyan"), (1, 1, "cyan"), (2, 1, "blue"), (3, 1, "blue"),
    (0, 2, "amber"), (1, 2, "amber"), (2, 2, "mint"), (3, 2, "mint"),
    (0, 3, "amber"), (1, 3, "amber"), (2, 3, "violet"), (3, 3, "violet"),
)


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


def draw_logo_mark(draw, x, y, cell, gap, radius):
    for col, row, shade in LOGO_PATTERN:
        draw_tile(draw, x + col * (cell + gap), y + row * (cell + gap),
                  cell, PALETTE[shade], radius)


def main_icon():
    # The bubble uses the exact same 4x4 tile layout as the larger LiveArea art.
    size = 128
    image = gradient((size, size), (15, 23, 42), (10, 17, 33))
    draw = ImageDraw.Draw(image)
    for x in range(0, size, 16):
        draw.line((x, 0, x, size), fill=(20, 31, 51), width=1)
    for y in range(0, size, 16):
        draw.line((0, y, size, y), fill=(20, 31, 51), width=1)

    cell, gap = 25, 2
    total = 4 * cell + 3 * gap
    origin = (size - total) // 2
    draw_logo_mark(draw, origin, origin, cell, gap, 4)
    image = image.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    image.save(OUT / "icon0.png", optimize=True)


def draw_tall_wordmark(draw, x, y, max_width, height):
    title_size = max(34, int(height * 0.125))
    tracking = max(1, int(title_size * 0.025))
    title_font = font(FONT_BOLD, title_size)
    title = "ARCADEBLOCK"
    widths = [draw.textlength(char, font=title_font) for char in title]
    total_width = sum(widths) + tracking * (len(title) - 1)
    while total_width > max_width and title_size > 30:
        title_size -= 1
        title_font = font(FONT_BOLD, title_size)
        widths = [draw.textlength(char, font=title_font) for char in title]
        total_width = sum(widths) + tracking * (len(title) - 1)
    tracking = max(1, int(title_size * 0.025))
    total_width = sum(widths) + tracking * (len(title) - 1)
    cursor = int(x)
    text_y = int(y)
    for index, char in enumerate(title):
        draw.text((cursor + 2, text_y + 3), char, font=title_font,
                  fill=(3, 8, 17), stroke_width=1, stroke_fill=(3, 8, 17))
        draw.text((cursor, text_y), char, font=title_font,
                  fill=(240, 245, 250), stroke_width=1,
                  stroke_fill=(74, 111, 143))
        cursor += int(widths[index]) + tracking
    underline_y = text_y + title_size + int(height * 0.035)
    draw.rounded_rectangle(
        (int(x), underline_y, int(x) + int(max_width * 0.48),
         underline_y + max(5, int(height * 0.018))),
        radius=4, fill=PALETTE["cyan"]
    )


def hero(size, with_title=True):
    width, height = size
    image = gradient(size)
    draw = ImageDraw.Draw(image)

    board_x, board_y = int(width * 0.59), int(height * 0.13)
    board_w, board_h = int(width * 0.34), int(height * 0.76)
    step_x, step_y = max(18, board_w // 7), max(18, board_h // 7)
    for x in range(board_x, board_x + board_w + 1, step_x):
        draw.line((x, board_y, x, board_y + board_h), fill=(29, 43, 68), width=1)
    for y in range(board_y, board_y + board_h + 1, step_y):
        draw.line((board_x, y, board_x + board_w, y), fill=(29, 43, 68), width=1)

    unit = int(min(width / 13.2, height / 7.2))
    gap = max(3, unit // 14)
    cell = unit - gap
    mark_w = 4 * cell + 3 * gap
    mark_h = mark_w
    origin_x = int(width * 0.68)
    origin_y = int((height - mark_h) / 2)
    draw_logo_mark(draw, origin_x, origin_y, cell, gap, max(5, unit // 10))

    if with_title:
        title_x = int(width * 0.075)
        title_y = int(height * 0.285)
        draw_tall_wordmark(draw, title_x, title_y,
                           int(width * 0.47), int(height * 0.53))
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
