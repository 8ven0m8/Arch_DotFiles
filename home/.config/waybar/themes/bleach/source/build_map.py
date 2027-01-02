"""Draw Seireitei from above and turn it into text: build_map.py OUTPUT_FILE   (needs pillow)

The output has two pictures of 216 x 43 characters, with a line "%" between them. First how bright
each place is (0-9), then what it is:
  r Rukongai   g streets   b houses   l houses with a light at night   d barracks   w the wall
  t Senzaikyu, the white tower   h Sokyoku Hill   s the Sokyoku   . nothing

From the series: a round city behind a wall, four gates, the white tower in the middle, the hill
beside it. There is no official plan of the rest, so the order of the barracks is made up.
"""
import math
import random
import sys

from PIL import Image, ImageDraw

COLS, ROWS, K = 216, 43, 8  # K: pixels for the width of a character, which is twice as high
W, H = COLS * K, ROWS * K * 2
CX, CY, RX, RY = W / 2, H * 0.535, W * 0.435, H * 0.415
KINDS = ".rgbldwths"
WALL = 34

light, kind = Image.new("L", (W, H)), Image.new("L", (W, H))
draw_light, draw_kind = ImageDraw.Draw(light), ImageDraw.Draw(kind)
rng = random.Random(13)


def at(r, a, up=0):
    """A place in the city: how far out (1 is the wall), the direction in degrees, the height."""
    return CX + RX * r * math.cos(math.radians(a)), CY + RY * r * math.sin(math.radians(a)) - up


def shape(points, level, what):
    draw_light.polygon(points, fill=round(level * 28))
    draw_kind.polygon(points, fill=KINDS.index(what))


def box(x0, y0, x1, y1, level, what):
    shape([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], level, what)


def sector(r0, r1, a0, a1, up=0):
    steps = [a0 + (a1 - a0) * i / 8 for i in range(9)]
    return [at(r0, a, up) for a in steps] + [at(r1, a, up) for a in reversed(steps)]


def rukongai():
    for _ in range(5200):
        r, a = 1.09 + rng.random() ** 1.5 * 0.75, rng.uniform(0, 360)
        off = abs((a + 45) % 90 - 45) * r
        x, y = at(r, a)
        if off < 2.2 or rng.random() < (r - 1.09) * 1.1:  # the roads to the gates
            continue
        w, h = rng.uniform(5, 13), rng.uniform(6, 13)
        box(x, y, x + w, y + h, rng.uniform(3, 6.6) * (1.25 - (r - 1) * 0.6), "r")


def houses(r0, r1, n):
    size = 360 / n
    for i in range(n):
        a = i * size
        if min(abs(a % 90), abs(a % 90 - 90)) < size * 0.3:
            continue  # the avenues from the four gates
        a0, a1 = a - size * 0.42, a + size * 0.42
        level = rng.uniform(5.2, 7.4)
        shape(sector(r0, r1, a0, a1), level * 0.62, "b")
        shape(sector(r0, r1, a0, a1, 9), level, rng.choice("bbbl"))  # the roof
        middle = (r0 + r1) / 2
        shape(sector(middle - 0.008, middle + 0.008, a0, a1, 12), level + 2, "b")  # its ridge


def barracks(i):
    a = -90 + (i + 0.5) * 360 / 13
    shape(sector(0.60, 0.80, a - 10.5, a + 10.5), 6.8, "d")
    shape(sector(0.62, 0.78, a - 9.0, a + 9.0), 2.2, "d")
    x, y = at(0.70, a)
    return x, y


def wall(front):
    span = range(0, 180) if front else range(180, 360)
    for a in span:
        p, q = at(1.0, a), at(1.0, a + 1.3)
        level = 6.4 if front else 4.6
        shape([p, q, (q[0], q[1] - WALL), (p[0], p[1] - WALL)], level - (1.6 if a % 6 == 0 else 0), "w")
        shape([(p[0], p[1] - WALL + 8), (q[0], q[1] - WALL + 8), (q[0], q[1] - WALL - 8), (p[0], p[1] - WALL - 8)], 8.8, "w")


def gate(a):
    x, y = at(1.0, a)
    wide = 62 if a % 180 else 36
    y += 6
    box(x - wide, y - 62, x + wide, y, 7.4, "w")
    box(x - wide * 0.55, y - 40, x + wide * 0.55, y, 1.5, "w")
    box(x - 3, y - 40, x + 3, y, 5, "w")
    shape([(x - wide - 22, y - 58), (x + wide + 22, y - 58), (x + wide - 6, y - 82), (x - wide + 6, y - 82)], 9, "w")


def hill(x, y):
    top, foot = y - 78, y + 16
    shape([(x - 176, foot), (x - 128, top + 12), (x - 96, top), (x + 104, top), (x + 138, top + 14), (x + 186, foot),
           (x + 90, foot + 20), (x - 80, foot + 20)], 5, "h")
    for i in range(24):  # cliffs
        cx = x - 140 + i * 12.4
        box(cx, top + 14 + rng.uniform(0, 10), cx + 4.5, foot + rng.uniform(-14, 8), rng.choice((3, 7)), "h")
    shape([(x - 124, top + 12), (x - 96, top - 6), (x + 104, top - 6), (x + 134, top + 12)], 8.4, "h")
    for post in (x - 46, x + 46):  # the execution stand, with the halberd between its posts
        box(post - 8, top - 104, post + 8, top + 2, 9, "s")
    box(x - 66, top - 108, x + 66, top - 92, 9, "s")
    box(x - 4, top - 134, x + 4, top + 2, 9, "s")
    shape([(x, top - 152), (x + 22, top - 122), (x + 4, top - 110), (x - 4, top - 110), (x - 10, top - 126)], 9, "s")


def tower(x, y):
    shape(sector(0, 0.2, 0, 180) + sector(0, 0.2, 180, 360), 1.2, "g")
    box(x - 84, y - 26, x + 84, y + 14, 6.4, "t")
    for dx, wide, high in ((-54, 17, 112), (54, 17, 100), (-24, 19, 152), (26, 19, 140), (0, 23, 192)):
        box(x + dx - wide, y - high, x + dx + wide * 0.35, y - 6, 9, "t")
        box(x + dx + wide * 0.35, y - high, x + dx + wide, y - 6, 5.6, "t")
        shape([(x + dx - wide, y - high), (x + dx + wide, y - high), (x + dx, y - high - 26)], 9, "t")
        for up in range(30, high - 10, 34):
            box(x + dx - 6, y - up - 8, x + dx + 2, y - up + 6, 2.5, "t")


def main(path):
    rukongai()
    shape(sector(0, 1, 0, 180), 0.9, "g")
    shape(sector(0, 1, 180, 360), 0.9, "g")
    wall(False)
    gate(270)
    for ring in ((0.86, 0.94, 64), (0.47, 0.55, 36), (0.32, 0.40, 26)):
        houses(*ring)
    halls = [barracks(i) for i in range(13)]
    tower_x, hill_x, y = CX - 110, CX + 150, CY + 8
    hill(hill_x, y + 8)
    shape([(tower_x + 40, y - 96), (hill_x - 110, y - 74), (hill_x - 110, y - 64), (tower_x + 40, y - 84)], 8.5, "t")  # bridge
    tower(tower_x, y + 22)
    wall(True)
    for a in (180, 0, 90):
        gate(a)

    small = light.resize((COLS, ROWS), Image.BOX)
    levels, kinds = [], []
    for row in range(ROWS):
        levels.append("")
        kinds.append("")
        for col in range(COLS):
            level = min(round(small.getpixel((col, row)) / 28), 9)
            cell = kind.crop((col * K, row * K * 2, (col + 1) * K, (row + 1) * K * 2)).getcolors()
            what = KINDS[max(cell, key=lambda c: (c[0] * (2 if c[1] >= KINDS.index("w") else 1), c[1]))[1]]
            levels[-1] += str(level if what != "." else 0)
            kinds[-1] += what
    with open(path, "w", encoding="ascii") as f:
        f.write("\n".join(levels) + "\n%\n" + "\n".join(kinds) + "\n")

    def share(x, y):
        return [round(x / W, 3), round(y / H, 3)]
    print("barracks", [share(*h) for h in halls])
    print("gates", {a: share(*at(1.0, a)) for a in (270, 0, 90, 180)})
    print("tower", share(tower_x, y + 22), "hill", share(hill_x, y))


main(sys.argv[1])
