"""Draw the world of One Piece and turn it into text: build_map.py OUTPUT_FOLDER   (needs pillow)

map.txt has two pictures of 216 x 43 characters, with a line "%" between them. First how bright each
place is (0-9), then what it is:
  s sea   c Calm Belt   g Grand Line   r Red Line   i island   t a town, lit at night
  w snow   k clouds   v the voyage   x Laugh Tale   b ships and the compass   m sea kings   . nothing
map.json has the names.

From the series: the Red Line and the Grand Line cross at right angles and make the four Blues,
Reverse Mountain is at one crossing and Mary Geoise at the other, the Calm Belts lie on both sides,
and the islands come in this order. The world is a globe, so Mary Geoise is at both edges here.
How far apart the islands are, their shapes, and the place of Laugh Tale are made up.
"""
import json
import math
import random
import sys

from PIL import Image, ImageDraw

COLS, ROWS, K = 216, 43, 8  # K: pixels for the width of a character, which is twice as high
W, H = COLS * K, ROWS * K * 2
KINDS = ".scgritwkvxbm"
TOP, BOTTOM, CALM = 0.355, 0.645, 0.075  # the Grand Line, and how wide a Calm Belt is

light, kind = Image.new("L", (W, H)), Image.new("L", (W, H))
draw_light, draw_kind = ImageDraw.Draw(light), ImageDraw.Draw(kind)
rng = random.Random(1997)


def shape(points, level, what):
    draw_light.polygon(points, fill=round(level * 28))
    draw_kind.polygon(points, fill=KINDS.index(what))


def box(x0, y0, x1, y1, level, what):
    shape([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], level, what)


def blob(x, y, a, b, rough=0.22, seed=None):
    r = random.Random(seed if seed is not None else rng.random())
    waves = [(n, r.uniform(0, 6.3), r.uniform(0.3, 1) * rough / n ** 0.5) for n in (2, 3, 5, 7)]
    out = []
    for i in range(60):
        t = i / 60 * 2 * math.pi
        k = 1 + sum(s * math.sin(n * t + p) for n, p, s in waves)
        out.append((x + a * k * math.cos(t), y + b * k * math.sin(t)))
    return out


def seas():
    box(0, 0, W, H, 0.6, "s")
    for _ in range(900):  # small waves
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        box(x, y, x + rng.uniform(12, 34), y + 8, rng.uniform(1.4, 3), "s")
    box(0, (TOP - CALM) * H, W, (BOTTOM + CALM) * H, 0, "c")  # not a breath of wind
    for y in (TOP - CALM, BOTTOM + CALM):
        for x in range(0, W, 24):
            box(x, y * H - 6, x + 10, y * H + 6, 3.6, "c")
    box(0, TOP * H, W, BOTTOM * H, 1.3, "g")
    for _ in range(420):  # wild water
        x, y = rng.uniform(0, W), rng.uniform(TOP * H, BOTTOM * H - 10)
        box(x, y, x + rng.uniform(10, 40), y + 11, rng.uniform(2.6, 5), "g")


def red_line(x, half):
    left, right = [], []
    for i in range(46):
        y = H * i / 45
        left.append((x - half + rng.uniform(-9, 9), y))
        right.append((x + half + rng.uniform(-9, 9), y))
    shape(left + right[::-1], 5.6, "r")
    for i in range(150):  # cliffs
        y, cx = rng.uniform(0, H), x + rng.uniform(-half * 0.8, half * 0.8)
        box(cx, y, cx + 7, y + rng.uniform(10, 36), rng.choice((3.4, 7.6)), "r")
    shape([(p[0] - 5, p[1]) for p in right] + [(p[0] + 4, p[1]) for p in right[::-1]], 8.4, "r")


def reverse_mountain(x):
    y = H / 2
    shape([(x - 74, y + 66), (x - 30, y - 40), (x, y - 92), (x + 30, y - 40), (x + 74, y + 66)], 6.6, "r")
    shape([(x, y - 92), (x + 30, y - 40), (x + 74, y + 66), (x + 24, y + 66)], 4.4, "r")
    shape([(x - 17, y - 58), (x, y - 92), (x + 17, y - 58), (x, y - 44)], 9, "w")
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):  # the four streams that run up
        for i in range(14):
            px, py = x + dx * (92 - i * 6.2), y + dy * (150 - i * 11)
            box(px - 6, py - 7, px + 6, py + 7, 7.6, "s")
    for i in range(12):  # and the one down into Paradise
        box(x + 8 + i * 9, y - 8 + i * 1.6, x + 20 + i * 9, y + 8 + i * 1.6, 9, "s")


def island(x, y, size, what="i", seed=None, town=True):
    x, y = x * W, y * H
    shape(blob(x, y + 5, size * 1.12, size * 0.82, seed=seed), 3, what)
    shape(blob(x, y, size, size * 0.7, seed=seed), 6, what)
    shape(blob(x - size * 0.12, y - size * 0.14, size * 0.6, size * 0.38, seed=seed), 8.4, what)
    if town:
        box(x - 5, y - 6, x + 6, y + 7, 9, "t")


def ship(x, y, k=1.0):
    x, y = x * W, y * H
    shape([(x - 34 * k, y), (x + 36 * k, y - 4 * k), (x + 24 * k, y + 20 * k), (x - 24 * k, y + 20 * k)], 9, "b")
    box(x - 2 * k, y - 54 * k, x + 3 * k, y, 9, "b")
    shape([(x - 26 * k, y - 46 * k), (x + 24 * k, y - 46 * k), (x + 30 * k, y - 10 * k), (x - 20 * k, y - 10 * k)], 7.6, "b")


def sea_king(x, y):
    x, y = x * W, y * H
    for i, r in enumerate((26, 20, 14)):
        cx = x + i * 50
        draw_light.arc((cx - r, y - r, cx + r, y + r), 180, 360, fill=230, width=11)
        draw_kind.arc((cx - r, y - r, cx + r, y + r), 180, 360, fill=KINDS.index("m"), width=11)


def compass(x, y, r):
    x, y = x * W, y * H
    for a in range(0, 360, 45):
        long, t = r if a % 90 == 0 else r * 0.55, math.radians(a)
        side = r * 0.17
        shape([(x + long * math.sin(t), y - long * math.cos(t)), (x + side * math.cos(t), y + side * math.sin(t)),
               (x - side * math.cos(t), y - side * math.sin(t))], 8.6 if a % 90 == 0 else 5.4, "b")


def voyage(points):
    """The way of the Straw Hats, as a dashed line."""
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        x0, y0, x1, y1 = x0 * W, y0 * H, x1 * W, y1 * H
        n = max(int(math.hypot(x1 - x0, y1 - y0) / 24), 1)
        for i in range(n):
            x, y = x0 + (x1 - x0) * (i + 0.5) / n, y0 + (y1 - y0) * (i + 0.5) / n
            box(x - 6, y - 7, x + 6, y + 7, 9, "v")


# name, place, size, what, where the name goes (below or above), on the way of the Straw Hats
BELOW, ABOVE = 0.062, -0.066
EAST = [("Dawn Island", 0.915, 0.10, 30, "i", BELOW), ("Orange Town", 0.80, 0.075, 20, "i", BELOW),
        ("Syrup Village", 0.69, 0.10, 22, "i", BELOW), ("Baratie", 0.60, 0.185, 0, "", BELOW * 0.8),
        ("Arlong Park", 0.665, 0.235, 22, "i", 0.058), ("Loguetown", 0.865, 0.235, 24, "i", 0.058)]
PARADISE = [("Whisky Peak", 0.585, 0.44, 15, "i", ABOVE), ("Little Garden", 0.625, 0.565, 19, "i", BELOW),
            ("Drum", 0.665, 0.42, 18, "w", ABOVE), ("Alabasta", 0.71, 0.55, 28, "i", 0.075),
            ("Jaya", 0.752, 0.435, 16, "i", BELOW), ("Water 7", 0.797, 0.56, 19, "i", BELOW),
            ("Enies Lobby", 0.842, 0.43, 16, "i", ABOVE), ("Thriller Bark", 0.875, 0.57, 18, "i", BELOW),
            ("Sabaody", 0.92, 0.45, 20, "i", ABOVE)]
NEW_WORLD = [("Punk Hazard", 0.075, 0.43, 20, "w", ABOVE), ("Dressrosa", 0.118, 0.57, 24, "i", 0.066),
             ("Zou", 0.162, 0.435, 15, "i", ABOVE), ("Whole Cake", 0.208, 0.565, 24, "i", 0.066),
             ("Wano", 0.255, 0.44, 28, "i", -0.078), ("Egghead", 0.305, 0.57, 19, "w", BELOW),
             ("Elbaph", 0.35, 0.44, 30, "i", -0.08)]
OTHERS = [("Skypiea", 0.752, 0.315, 0, "", -0.052), ("Amazon Lily", 0.955, 0.685, 17, "i", 0.055),
          ("Lvneel", 0.12, 0.10, 26, "i", BELOW), ("Flevance", 0.27, 0.17, 24, "w", BELOW), ("Germa", 0.37, 0.09, 18, "i", BELOW),
          ("Ohara", 0.41, 0.83, 25, "i", BELOW), ("Baterilla", 0.62, 0.83, 24, "i", BELOW), ("Karate Island", 0.86, 0.80, 18, "i", BELOW)]


def main(folder):
    seas()
    red_line(W / 2, 52)
    red_line(0, 34)
    red_line(W, 34)
    reverse_mountain(W / 2)
    east = [p[1:3] for p in EAST]
    voyage(east[:3] + [(0.60, 0.17)] + east[4:5] + [(0.80, 0.26)] + east[5:])
    voyage([east[5], (0.80, 0.292), (0.62, 0.285), (0.545, 0.33)])
    voyage([(0.55, 0.5)] + [p[1:3] for p in PARADISE] + [(0.985, 0.52)])
    voyage([(0.02, 0.52)] + [p[1:3] for p in NEW_WORLD])
    for name, x, y, size, what, _label in EAST + PARADISE + NEW_WORLD + OTHERS:
        if size:
            island(x, y, size, what, seed=name)
    ship(0.60, 0.17, 0.75)  # the Baratie, a restaurant on a ship
    for dx, dy, r in ((-22, 4, 17), (0, -4, 22), (24, 4, 17)):  # Skypiea, above Jaya
        shape(blob(0.752 * W + dx, 0.315 * H + dy, r, r * 0.75, 0.08), 8, "k")
    ship(0.395, 0.545, 0.9)  # the Thousand Sunny, on its way
    x, y = 0.445 * W, 0.44 * H  # where the treasure should be
    for s in (-1, 1):
        shape([(x - 24, y - s * 26 - 7), (x - 12, y - s * 26 - 7), (x + 24, y + s * 26 + 7), (x + 12, y + s * 26 + 7)], 9, "x")
    sea_king(0.18, 0.312)
    sea_king(0.60, 0.688)
    compass(0.13, 0.86, 84)

    small = light.resize((COLS, ROWS), Image.BOX)
    levels, kinds = [], []
    for row in range(ROWS):
        levels.append("")
        kinds.append("")
        for col in range(COLS):
            level = min(round(small.getpixel((col, row)) / 28), 9)
            cell = kind.crop((col * K, row * K * 2, (col + 1) * K, (row + 1) * K * 2)).getcolors()
            what = KINDS[max(cell, key=lambda c: (c[0] * (2.4 if KINDS[c[1]] in "tvxbm" else 1), c[1]))[1]]
            levels[-1] += str(level)
            kinds[-1] += what if level else "."
    with open(folder + "/map.txt", "w", encoding="ascii") as f:
        f.write("\n".join(levels) + "\n%\n" + "\n".join(kinds) + "\n")

    big = [("NORTH BLUE", 0.25, 0.05), ("EAST BLUE", 0.76, 0.028), ("WEST BLUE", 0.31, 0.95), ("SOUTH BLUE", 0.76, 0.955)]
    places = [dict(at=[x, y], kanji=name, color="color1") for name, x, y in big]
    places += [dict(at=[x, y], kanji=name, color="focused2") for name, x, y in (("NEW WORLD", 0.25, 0.69), ("PARADISE", 0.75, 0.695))]
    places += [dict(at=[x, round(y + label, 3)], name=name) for name, x, y, _s, _w, label in EAST + PARADISE + NEW_WORLD + OTHERS]
    places += [dict(at=[0.5, 0.67], name="Reverse Mountain", color="focused2"), dict(at=[0.445, 0.53], name="Laugh Tale?", color="focused"),
               dict(at=[0.0, 0.62], name="Mary Geoise", color="focused2"), dict(at=[1.0, 0.62], name="Mary Geoise", color="focused2")]
    about = dict(name="Grand Line", title="The Grand Line", font="Pirate Letters",
                 colors=dict(s="#5B8FD0", c="borders", g="#7CC4F0", r="#D9674A", i="#E3C27A", t="text", w="#FFFFFF", k="#F3ECFF",
                             v="focused", x="focused", b="text", m="color1"),
                 lamps="t", lamp="urgent", places=places)
    with open(folder + "/map.json", "w", encoding="utf-8") as f:
        f.write(json.dumps(about, ensure_ascii=False, indent=1) + "\n")


main(sys.argv[1])
