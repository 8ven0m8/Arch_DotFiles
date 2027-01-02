"""Draw the ninja world and turn it into text: build_map.py OUTPUT_FOLDER   (needs pillow)

map.txt has two pictures of 216 x 43 characters, with a line "%" between them. First how bright each
place is (0-9), then what it is:
  s sea   f Land of Fire   d Land of Wind   e Land of Earth   q Land of Lightning   w Land of Water
  n small countries   m mist   r rain   z lightning   t a village, lit at night   x Akatsuki   . nothing
map.json has the names.

Where the countries and villages are follows the maps of the series. The coasts are simplified, and
the trees, dunes and mountains are only there to tell the countries apart.
"""
import json
import math
import random
import sys

from PIL import Image, ImageDraw

COLS, ROWS, K = 216, 43, 8  # K: pixels for the width of a character, which is twice as high
W, H = COLS * K, ROWS * K * 2
KINDS = ".sfdeqwnmrztx"
rng = random.Random(7)
light, kind = Image.new("L", (W, H)), Image.new("L", (W, H))
draw_light, draw_kind = ImageDraw.Draw(light), ImageDraw.Draw(kind)

# The points below are on a map of 1200 x 706.
NORTH_COAST = [(332, 0), (346, 40), (355, 84), (338, 140), (365, 182), (386, 170), (430, 178), (426, 206), (412, 214)]
EARTH = [(0, 0)] + NORTH_COAST + [(392, 325), (366, 345), (275, 380), (186, 375), (155, 325), (0, 322)]
WIND = [(0, 406), (75, 368), (128, 368), (175, 400), (280, 446), (337, 472), (366, 590), (362, 640), (382, 706), (0, 706)]
FIRE = [(388, 337), (470, 334), (520, 336), (580, 346), (628, 346), (655, 378), (712, 434), (722, 462), (727, 492), (707, 562), (738, 584),
        (850, 554), (860, 588), (800, 610), (745, 645), (718, 682), (716, 706), (625, 706), (640, 674), (690, 630), (684, 600), (560, 602),
        (522, 604), (476, 660), (476, 575), (440, 510), (396, 490), (380, 460), (372, 410), (376, 360)]
LIGHTNING = [(692, 250), (735, 214), (785, 162), (808, 95), (838, 50), (850, 0), (1050, 0), (1012, 60), (1000, 110), (1020, 170), (1000, 240),
             (975, 270), (945, 252), (930, 275), (850, 282), (800, 302), (716, 306)]
SMALL = [(412, 214), (476, 218), (512, 200), (512, 168), (560, 122), (600, 130), (612, 180), (598, 208), (560, 226), (552, 268), (612, 268),
         (616, 250), (650, 246), (692, 250), (716, 306), (668, 322), (690, 362), (735, 392), (770, 400), (765, 430), (735, 458), (722, 462),
         (655, 378), (628, 346), (476, 340), (388, 337), (376, 360), (380, 460), (440, 510), (476, 575), (476, 660), (420, 668), (382, 706),
         (362, 640), (366, 590), (337, 472), (175, 400), (128, 368), (0, 406), (0, 322), (155, 325), (186, 375), (275, 380), (366, 345), (392, 325)]
BORDERS = [EARTH[len(NORTH_COAST):], WIND[:9], FIRE[:7], FIRE[-7:] + FIRE[:1], [(692, 250), (716, 306)], [(476, 218), (462, 270), (470, 334)],
           [(552, 268), (532, 300), (516, 334)], [(584, 270), (590, 310), (582, 346)], [(612, 268), (640, 300), (668, 322)],
           [(275, 380), (290, 410), (280, 446)], [(366, 345), (330, 362), (324, 400), (345, 422), (376, 410)], [(337, 472), (380, 460)],
           [(0, 384), (75, 330)]]
EAST = [[(1200, 192), (1165, 235), (1110, 252), (1090, 285), (1095, 325), (1130, 312), (1155, 340), (1200, 318)],
        [(1200, 432), (1165, 505), (1108, 555), (1110, 584), (1140, 580), (1200, 520)],
        [(925, 322), (880, 330), (845, 360), (838, 392), (866, 390), (918, 350)], [(820, 418), (800, 448), (812, 454), (824, 440)]]
WATER = [(1018, 522, 52, 58), (1070, 440, 21, 38), (1016, 440, 20, 16), (944, 466, 19, 26), (1090, 524, 14, 22), (920, 542, 19, 16), (888, 572, 12, 12),
         (918, 592, 19, 19), (976, 577, 17, 13), (1060, 592, 15, 18), (1106, 634, 23, 26), (908, 660, 33, 46), (1016, 600, 8, 10), (1012, 630, 7, 9)]
UZU = (758, 507, 14, 13)


def put(p):
    return p[0] / 1200 * W, p[1] / 706 * H


def shape(points, level, what):
    draw_light.polygon(points, fill=round(level * 28))
    draw_kind.polygon(points, fill=KINDS.index(what))


def box(x0, y0, x1, y1, level, what):
    shape([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], level, what)


def rough(points):
    """The same line with small bays."""
    out = []
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        n = max(int(math.hypot(x1 - x0, y1 - y0) / 22), 1)
        for i in range(n):
            k = i / n
            j = 5 if i else 0
            out.append((x0 + (x1 - x0) * k + rng.uniform(-j, j), y0 + (y1 - y0) * k + rng.uniform(-j, j)))
    return out


def island(x, y, a, b):
    phase = [rng.uniform(0, 6.3) for _ in range(3)]
    return [(x + a * k * math.cos(t), y + b * k * math.sin(t)) for t in (i / 26 * 2 * math.pi for i in range(26))
            for k in (1 + 0.13 * math.sin(2 * t + phase[0]) + 0.09 * math.sin(3 * t + phase[1]) + 0.07 * math.sin(5 * t + phase[2]),)]


def country(points, level, what, coast=True):
    land = [put(p) for p in points]
    if coast:  # a shadow in the water, so that the land stands out
        shape([(x + 7, y + 12) for x, y in land], 0, "s")
    shape(land, level, what)
    mask = Image.new("1", (W, H))
    ImageDraw.Draw(mask).polygon(land, fill=1)
    return mask


def spread(mask, n, margin=10):
    """Random places in a country, from top to bottom."""
    found = []
    while len(found) < n:
        x, y = rng.uniform(margin, W - margin), rng.uniform(margin, H - margin)
        if all(mask.getpixel((min(max(int(x + dx), 0), W - 1), min(max(int(y + dy), 0), H - 1))) for dx, dy in ((0, 0), (margin, 0), (-margin, 0), (0, margin), (0, -margin))):
            found.append((x, y))
    return sorted(found, key=lambda p: p[1])


def peak(x, y, a, b, what, snow=False):
    shape([(x - a, y), (x, y - b), (x + a, y)], 7.4, what)
    shape([(x, y - b), (x + a, y), (x + a * 0.1, y)], 3.4, what)
    if snow:
        shape([(x - a * 0.3, y - b * 0.7), (x, y - b), (x + a * 0.3, y - b * 0.7)], 9, what)


def seas():
    box(0, 0, W, H, 0.6, "s")
    for _ in range(620):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        box(x, y, x + rng.uniform(14, 40), y + 8, rng.uniform(1.4, 3), "s")


def lands():
    small = country(SMALL, 4.4, "n")
    earth = country(rough(EARTH[:1] + NORTH_COAST) [:-1] + EARTH[len(NORTH_COAST):], 3.8, "e", False)
    wind = country(WIND, 4.6, "d", False)
    fire = country(FIRE, 3.8, "f", False)
    lightning = country(LIGHTNING, 3.8, "q", False)
    for points in EAST:
        country(points, 5, "n")
    for spot in WATER:
        mask = country(island(*spot), 5.4, "w")
        for x, y in spread(mask, max(spot[2] // 5, 1), 5):
            peak(x, y + 8, 12, 20, "w")
    country(island(*UZU), 6, "n")

    for x, y in spread(small, 210, 6):
        box(x - 7, y - 5, x + 7, y + 4, rng.choice((5.2, 6.4)), "n")
    for x, y in spread(earth, 105):
        peak(x, y + 14, rng.uniform(13, 27), rng.uniform(22, 46), "e")
    for x, y in spread(wind, 120):  # dunes
        a = rng.uniform(18, 40)
        shape([(x - a, y + 7), (x - a * 0.2, y - 9), (x + a, y + 7), (x - a * 0.1, y - 1)], 7.6, "d")
    for x, y in spread(fire, 330, 9):  # trees
        shape([(x - 9, y + 11), (x, y - 14), (x + 9, y + 11)], rng.choice((5, 6.2, 7.6)), "f")
    for x, y in spread(lightning, 52):
        peak(x, y + 16, rng.uniform(15, 26), rng.uniform(40, 70), "q", True)
    for points in BORDERS:
        line = [put(p) for p in points]
        draw_light.line(line, fill=0, width=11)
        draw_kind.line(line, fill=0, width=11)


def signs():
    for x, y in ((790, 118), (985, 92), (905, 236)):  # it is named after its storms
        px, py = put((x, y))
        shape([(px + 9, py - 44), (px - 14, py + 4), (px + 1, py + 4), (px - 10, py + 42), (px + 18, py - 10), (px + 3, py - 10), (px + 21, py - 44)], 9, "z")
    x, y = put((322, 432))  # it always rains here
    for i in range(26):
        rx, ry = x + rng.uniform(-62, 62), y + rng.uniform(-36, 30)
        shape([(rx, ry), (rx + 5, ry), (rx - 3, ry + 17), (rx - 8, ry + 17)], 7.5, "r")
    for i in range(34):  # the mist
        mx, my = put((rng.uniform(870, 1130), rng.uniform(405, 690)))
        box(mx, my, mx + rng.uniform(26, 70), my + 8, rng.uniform(3, 5), "m")
    x, y = put(UZU[:2])  # whirlpools
    for i in range(70):
        a, r = i * 0.24, 26 + i * 0.75
        box(x + r * math.cos(a) - 4, y + r * 0.62 * math.sin(a) - 5, x + r * math.cos(a) + 4, y + r * 0.62 * math.sin(a) + 5, 6, "s")


# name, place, where its name goes, large
VILLAGES = [("Konohagakure", 507, 446, 0, 30, True), ("Sunagakure", 243, 598, 0, 30, True), ("Kirigakure", 1000, 523, 0, 32, True),
            ("Kumogakure", 851, 212, 0, 30, True), ("Iwagakure", 324, 226, -10, 30, True), ("Ame", 329, 437, 0, 27, False), ("Kusa", 345, 384, -38, 0, False),
            ("Taki", 428, 283, 0, 27, False), ("Oto", 553, 310, 0, -27, False), ("Yu", 612, 316, 26, 0, False), ("Shimo", 664, 285, 0, -27, False),
            ("Ishi", 229, 407, 0, 26, False), ("Uzushio", 758, 507, 0, 36, False), ("Tani", 417, 575, 0, 27, False)]


def main(folder):
    seas()
    lands()
    signs()
    places = []
    for name, x, y, dx, dy, large in VILLAGES:
        px, py = put((x, y))
        a = 13 if large else 8
        box(px - a - 6, py - a - 8, px + a + 6, py + a + 8, 0, ".")
        box(px - a, py - a, px + a, py + a, 9, "t")
        places.append(dict(at=[round((x + dx) / 1200, 3), round((y + dy) / 706, 3)], name=name, **({"color": "focused2"} if large else {})))
    for name, x, y, dy in (("Valley of the End", 545, 349, 21), ("Akatsuki", 396, 540, -22)):
        px, py = put((x, y))
        box(px - 8, py - 8, px + 8, py + 8, 9, "x")
        places.append(dict(at=[round(x / 1200, 3), round((y + dy) / 706, 3)], name=name, color="urgent"))
    for sign, name, x, y in (("火", "Land of Fire", 622, 486), ("風", "Land of Wind", 120, 520), ("土", "Land of Earth", 160, 150),
                             ("雷", "Land of Lightning", 920, 120), ("水", "Land of Water", 1080, 372)):
        places.append(dict(at=[round(x / 1200, 3), round(y / 706, 3)], kanji=sign, name=name, color="focused"))

    small = light.resize((COLS, ROWS), Image.BOX)
    levels, kinds = [], []
    for row in range(ROWS):
        levels.append("")
        kinds.append("")
        for col in range(COLS):
            level = min(round(small.getpixel((col, row)) / 28), 9)
            cell = kind.crop((col * K, row * K * 2, (col + 1) * K, (row + 1) * K * 2)).getcolors()
            what = KINDS[max(cell, key=lambda c: (c[0] * (2.2 if KINDS[c[1]] in "tzxr" else 1), c[1]))[1]]
            levels[-1] += str(level)
            kinds[-1] += what if level else "."
    with open(folder + "/map.txt", "w", encoding="ascii") as f:
        f.write("\n".join(levels) + "\n%\n" + "\n".join(kinds) + "\n")
    about = dict(name="Ninja World", title='<span weight="normal">忍界</span>  The Ninja World', font="Ninja Letters",
                 colors=dict(s="#4F86B8", f="#7CC26A", d="#E8C27A", e="#C08A62", q="#B9B2E6", w="#6FC6D8", n="#B7B07E", m="#DCE8EE",
                             r="#8CC8FF", z="#FFE14D", t="#FFFFFF", x="urgent"),
                 lamps="t", lamp="focused2", places=places)
    with open(folder + "/map.json", "w", encoding="utf-8") as f:
        f.write(json.dumps(about, ensure_ascii=False, indent=1) + "\n")


main(sys.argv[1])
