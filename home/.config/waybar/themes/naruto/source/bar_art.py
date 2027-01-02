"""Draw what is behind the bar: bar_art.py OUTPUT_FOLDER. Three times the size it is shown at.

left    a summoning scroll
center  the cloak of the Akatsuki
right   the chakra cloak of the Nine-Tails
Each comes in one piece for the ends and one for the middle, and turned for a bar at the side.
"""
import math
import random
import sys

HIGH = 102


def path(d, fill, extra=""):
    return f'<path d="{d}" fill="{fill}" {extra}/>'


def rect(x, y, w, h, fill, extra=""):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" {extra}/>'


def scroll(long):
    rng = random.Random(2)
    out = ['<defs><linearGradient id="p" x2="0" y2="1"><stop offset="0" stop-color="#d9c79c"/><stop offset=".2" stop-color="#f7edd3"/>'
           '<stop offset=".8" stop-color="#f3e6c6"/><stop offset="1" stop-color="#cdb98a"/></linearGradient>'
           '<linearGradient id="r"><stop offset="0" stop-color="#7d1f12"/><stop offset=".4" stop-color="#e8622c"/><stop offset="1" stop-color="#8f2614"/></linearGradient></defs>',
           rect(28, 10, long - 56, HIGH - 20, "url(#p)")]
    for y in (10, HIGH - 19):  # cloth along the edges
        out += [rect(28, y, long - 56, 9, "#2f6b45"), rect(28, y + (9 if y < 50 else -2.5), long - 56, 2.5, "#d9a63a")]
    for _ in range(16):
        x, y = rng.uniform(70, long - 70), rng.uniform(28, HIGH - 28)
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{rng.uniform(3, 9):.0f}" fill="#b99a5a" fill-opacity=".12"/>')
    for x in (7, long - 41):  # the rolls
        out += [rect(x + 11, 1, 12, HIGH - 2, "#241812", 'rx="4"'), rect(x, 8, 34, HIGH - 16, "url(#r)", 'rx="8" stroke="#3a0f08" stroke-width="2.5"')]
        out += [rect(x + 1.5, y, 31, 3.5, "#d9a63a") for y in (19, HIGH - 23)]
    return "".join(out)


def akatsuki(long):
    out = [rect(3, 6, long - 6, HIGH - 12, "#0d0b0d", 'rx="16" fill-opacity=".96"'),
           rect(18, HIGH - 13, long - 36, 4, "#c8142a", 'rx="2"'), rect(18, 9, long - 36, 2, "#3a2a30", 'rx="1"')]
    puffs = ((26, 58, 17), (45, 40, 20), (68, 38, 17), (86, 53, 16), (72, 63, 14), (50, 64, 15))
    curls = ("M20 62 C22 48 38 50 36 62", "M42 46 C46 30 64 34 60 48", "M70 58 C72 46 88 46 88 58")
    for flip in (False, True):
        cloud = "".join(f'<circle cx="{x}" cy="{y}" r="{r + 4}" fill="#f7efe6"/>' for x, y, r in puffs)
        cloud += "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="#d0142c"/>' for x, y, r in puffs)
        cloud += "".join(path(d, "none", 'stroke="#f7efe6" stroke-width="3.4" stroke-linecap="round"') for d in curls)
        out.append(f'<g transform="translate({long} 0) scale(-1 1)">{cloud}</g>' if flip else f"<g>{cloud}</g>")
    return "".join(out)


FLAME = 96  # the chakra repeats after this much, so that its middle can be tiled


def chakra(long, cap, part=None, wide=0):
    """The core lies on the flames and is stretched, so that the repeated flames show no joints.
    wide: how much wider the core is, for the clock on a bar at the side."""
    def edge(top, reach):
        """Flames along one side, a tall and a small one in turn, all leaning the same way."""
        base, sign = (33 - wide, -1) if top else (HIGH - 29 + wide, 1)
        reach -= wide

        def tongue(x, wide, high):
            def at(across, up):
                return f"{x + wide * across:.1f} {base + sign * high * up:.1f}"
            return f" L{at(0, 0)} C{at(0.02, 0.62)} {at(0.55, 0.42)} {at(0.94, 1)} C{at(0.8, 0.66)} {at(0.82, 0.24)} {at(1, 0)}"
        d = f"M30 {base}" + tongue(cap - 36, 36, reach * 0.55)
        for x in range(cap, long - cap, FLAME):
            d += tongue(x, 58, reach) + tongue(x + 58, 38, reach * 0.55)
        return d + tongue(long - cap, 36, reach * 0.55) + f" L{long - 30} {base} L{long - 30} 52 L30 52Z"

    flames = [path(edge(True, 32), "#f2600c"), path(edge(False, 28), "#f2600c"), path(edge(True, 21), "#ffa51f"), path(edge(False, 18), "#ffa51f")]
    core = [rect(6 + i, 28 - wide + i * 0.6, long - 12 - 2 * i, HIGH - 52 + 2 * wide - i * 1.2, color, 'rx="24"') for i, color in ((0, "#ffa51f"), (5, "#ffcf47"))]
    if part:
        return "".join(flames if part == "flames" else core)
    out = flames + core
    for x, flip in ((37, 1), (long - 37, -1)):  # the black marks on the cloak
        out.append(f'<g transform="translate({x} 53) scale({flip * 1.05} 1.05)"><circle r="11" cy="-3" fill="#2a1206"/>'
                   + path("M11 -4 C13 10 3 19 -12 18 C-2 14 2 9 -1 5Z", "#2a1206") + '<circle r="3.6" cy="-3" fill="#ffcf47"/></g>')
    return "".join(out)


def save(name, size, box, inside, stretch=False):
    w, h = size
    with open(f"{sys.argv[1]}/{name}.svg", "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{box}"'
                f'{" preserveAspectRatio=" + chr(34) + "none" + chr(34) if stretch else ""}>{inside}</svg>\n')


# name, the length of the ends that aren't stretched, the whole length, what is repeated in the middle
FIRE = 2 * 75 + 8 * FLAME
for name, cap, long, art, tile in (("left", 60, 900, scroll(900), 0), ("center", 120, 900, akatsuki(900), 0),
                                   ("right", 75, FIRE, chakra(FIRE, 75), FLAME)):
    turned = f'<g transform="translate({HIGH} 0) rotate(90)">{art}</g>'
    middle = tile or long - 2 * cap
    save(f"bar-{name}", (long, HIGH), f"0 0 {long} {HIGH}", art)
    save(f"bar-{name}-middle", (middle, HIGH), f"{cap} 0 {middle} {HIGH}", art, True)
    save(f"bar-{name}-upright", (HIGH, long), f"0 0 {HIGH} {long}", turned)
    save(f"bar-{name}-upright-middle", (HIGH, middle), f"0 {cap} {HIGH} {middle}", turned, True)

long = FIRE - 150
for name, part, wide in (("core", "core", long), ("middle", "flames", FLAME)):
    save(f"bar-right-{name}", (wide, HIGH), f"75 0 {wide} {HIGH}", chakra(FIRE, 75, part), True)
    save(f"bar-right-upright-{name}", (HIGH, wide), f"0 75 {HIGH} {wide}",
         f'<g transform="translate({HIGH} 0) rotate(90)">{chakra(FIRE, 75, part, 13)}</g>', True)
save("bar-right-upright", (HIGH, FIRE), f"0 0 {HIGH} {FIRE}", f'<g transform="translate({HIGH} 0) rotate(90)">{chakra(FIRE, 75, None, 13)}</g>')

# Clouds at the bottom of the trays, faint
W, H = 1200, 260
clouds = []
for x, y, k in ((40, 120, 1.5), (420, 165, 1.0), (640, 90, 1.7), (1010, 160, 1.1)):
    clouds.append(f'<g transform="translate({x} {y}) scale({k})" fill="none" stroke="#e0263a" stroke-width="3" stroke-linecap="round">'
                  '<path d="M4 58 C-14 58 -12 30 8 32 C8 6 46 0 54 20 C70 6 98 18 92 38 C112 38 112 58 96 58 Z"/>'
                  '<path d="M20 48 C20 34 38 34 36 48 M48 34 C50 18 70 22 66 36"/></g>')
save("clouds", (W, H), f"0 0 {W} {H}", f'<g opacity=".2">{"".join(clouds)}</g>')
