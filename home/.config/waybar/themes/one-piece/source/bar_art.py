"""Draw what is behind the bar: bar_art.py OUTPUT_FOLDER. Three times the size it is shown at.

left    a scroll of parchment, for the pirate's log
center  a cloud, for Gear 5
right   a wave like on a woodblock print, for Wano and the open sea
Each comes in one piece for the ends and one for the stretched middle, and turned for a bar at the side.
"""
import math
import random
import sys

LONG, HIGH, CAP = 900, 102, 78  # CAP: the ends that aren't stretched


def path(points, color, extra="", closed=True):
    return f'<path fill="{color}" {extra} d="M' + " L".join(f"{x:.1f} {y:.1f}" for x, y in points) + ('Z"/>' if closed else '"/>')


def circle(x, y, r, color, extra=""):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{color}" {extra}/>'


def scroll():
    rng = random.Random(5)
    n = 90
    top = [(30 + (LONG - 60) * i / n, 13 + rng.uniform(-2.2, 2.2)) for i in range(n + 1)]
    bottom = [(LONG - 30 - (LONG - 60) * i / n, HIGH - 13 + rng.uniform(-2.2, 2.2)) for i in range(n + 1)]
    for side in (top, bottom):  # a few tears
        for i in rng.sample(range(12, n - 12), 4):
            side[i] = (side[i][0], side[i][1] + (8 if side is top else -8))
    out = ['<defs><linearGradient id="p" x2="0" y2="1"><stop offset="0" stop-color="#c79a58"/><stop offset=".16" stop-color="#ecd3a0"/>'
           '<stop offset=".8" stop-color="#e6c88f"/><stop offset="1" stop-color="#b98645"/></linearGradient>'
           '<linearGradient id="r"><stop offset="0" stop-color="#8a5a2a"/><stop offset=".35" stop-color="#f3dcae"/>'
           '<stop offset="1" stop-color="#9a6a35"/></linearGradient></defs>',
           path(top + bottom, "url(#p)", 'stroke="#6b431c" stroke-width="2.5"')]
    for _ in range(26):  # stains
        out.append(circle(rng.uniform(90, LONG - 90), rng.uniform(24, HIGH - 24), rng.uniform(3, 13), "#a8743a", 'fill-opacity=".13"'))
    for x in (8, LONG - 42):  # the rolled ends, on a wooden stick with gold knobs
        out.append(f'<rect x="{x + 12}" y="1" width="10" height="{HIGH - 2}" rx="4" fill="#e9b44c" stroke="#5a3412" stroke-width="2"/>')
        out.append(f'<rect x="{x}" y="9" width="34" height="{HIGH - 18}" rx="9" fill="url(#r)" stroke="#5a3412" stroke-width="2.5"/>')
    return "".join(out)


PUFF = 42  # the cloud's edge repeats after this much, so that its middle can be tiled


def cloud(long):
    puffs = [(x, 31, 22.5) for x in range(CAP - PUFF, long - CAP + PUFF + 1, PUFF)]
    puffs += [(x, HIGH - 31, 22.5) for x in range(CAP - PUFF // 2, long - CAP + PUFF, PUFF)]
    puffs += [(27, 53, 23), (long - 27, 53, 23), (38, HIGH - 32, 21), (long - 38, HIGH - 32, 21)]
    out = [circle(x, y, r + 2.8, "#7b4fc4") for x, y, r in puffs]  # the outline
    out += [circle(x, y + 1.5, r, "#d9c6fb") for x, y, r in puffs]  # the shade below
    out.append(f'<rect x="30" y="24" width="{long - 60}" height="{HIGH - 48}" fill="#fbf7ff"/>')
    out += [circle(x, y - (2.5 if y > 60 else 0), r - 2, "#fbf7ff") for x, y, r in puffs]
    for x, y, flip in ((32, 54, 1), (long - 32, 54, -1)):  # curls like in his hair
        spiral = [(x + flip * (2 + a * 1.25) * math.cos(a), y + (2 + a * 1.25) * math.sin(a)) for a in (i * 0.35 for i in range(28))]
        out.append(path(spiral, "none", 'stroke="#a77be8" stroke-width="3" stroke-linecap="round"', closed=False))
    return "".join(out)


def wave():
    out = ['<defs><linearGradient id="w" x2="0" y2="1"><stop offset="0" stop-color="#2b5c95"/><stop offset=".55" stop-color="#17305f"/>'
           '<stop offset="1" stop-color="#0d1b3c"/></linearGradient></defs>']
    top = [(56 + (LONG - 112) * i / 60, 12 + 3.2 * math.sin(i * 0.9)) for i in range(61)]
    body = [(20, HIGH - 8), (12, 60), (26, 26)] + top + [(LONG - 26, 26), (LONG - 12, 60), (LONG - 20, HIGH - 8)]
    out.append(path(body, "url(#w)", 'fill-opacity=".97"'))
    for row, y in enumerate((HIGH + 4, HIGH - 12)):  # the wave pattern of a kimono, faint
        for x in range(40 + row * 23, LONG - 40, 46):
            for r in (22, 14, 6):
                out.append(f'<path d="M{x - r} {y} A{r} {r} 0 0 1 {x + r} {y}" fill="none" stroke="#7fb2e0" stroke-opacity=".2" stroke-width="2"/>')
    out.append(f'<rect x="14" y="{HIGH - 9}" width="{LONG - 28}" height="5" rx="2" fill="#e9b44c"/>')
    out.append(path(top, "none", 'stroke="#f6f1e4" stroke-width="5" stroke-linecap="round"', closed=False))

    def claw(flip):
        """The breaking crest, with its fingers of foam."""
        def at(x, y):
            return (x, y) if flip > 0 else (LONG - x, y)
        crest = [at(x, y) for x, y in ((62, 9), (44, 4), (26, 7), (12, 20), (5, 40), (6, 58), (13, 49), (14, 62), (21, 50), (24, 60), (29, 45), (35, 50), (37, 36), (46, 34), (50, 24), (62, 18))]
        parts = [path(crest, "#f6f1e4", 'stroke="#17305f" stroke-width="2" stroke-linejoin="round"')]
        inner = [at(x, y) for x, y in ((56, 13), (42, 11), (28, 15), (18, 26), (13, 40))]
        parts.append(path(inner, "none", 'stroke="#5f9bd0" stroke-width="3" stroke-linecap="round"', closed=False))
        for x, y, r in ((7, 72, 3), (15, 80, 2.2), (26, 70, 2), (4, 86, 2), (34, 62, 1.8)):
            parts.append(circle(*at(x, y), r, "#f6f1e4"))
        return "".join(parts)
    out += [claw(1), claw(-1)]
    return "".join(out)


def save(folder, name, size, box, inside, stretch=False):
    w, h = size
    with open(f"{folder}/{name}.svg", "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{box}"'
                f'{" preserveAspectRatio=" + chr(34) + "none" + chr(34) if stretch else ""}>{inside}</svg>\n')


folder = sys.argv[1]
CLOUD = 2 * CAP + 18 * PUFF
for name, art, long in (("left", scroll(), LONG), ("center", cloud(CLOUD), CLOUD), ("right", wave(), LONG)):
    turned = f'<g transform="translate({HIGH} 0) rotate(90)">{art}</g>'
    middle = PUFF if name == "center" else long - 2 * CAP
    save(folder, f"bar-{name}", (long, HIGH), f"0 0 {long} {HIGH}", art)
    save(folder, f"bar-{name}-middle", (middle, HIGH), f"{CAP} 0 {middle} {HIGH}", art, True)
    save(folder, f"bar-{name}-upright", (HIGH, long), f"0 0 {HIGH} {long}", turned)
    save(folder, f"bar-{name}-upright-middle", (HIGH, middle), f"0 {CAP} {HIGH} {middle}", turned, True)

# The sea at the bottom of the trays: rows of waves that fade out upwards.
W, H = 1200, 420
sea = []
for row in range(12):
    y, fade = H - row * 30, 0.2 * (1 - row / 12) ** 1.4
    for x in range(-60 + (row % 2) * 60, W + 60, 120):
        for r in (56, 40, 24, 9):
            sea.append(f'<path d="M{x - r} {y} A{r} {r} 0 0 1 {x + r} {y}" fill="none" stroke="#8fc3f0" stroke-opacity="{fade:.3f}" stroke-width="3"/>')
save(folder, "sea", (W, H), f"0 0 {W} {H}", "".join(sea))
