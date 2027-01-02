"""Draw the bar's ink strokes: brush.py OUTPUT_FOLDER. Three times the size they are shown at."""
import random
import sys

INK, BLOOD = "#0B0B0E", "#C4152A"
LONG, HIGH, CAP = 900, 102, 78  # CAP: the ends that border-image doesn't stretch


def edge(rng, a, b, y, rough, step=9):
    """Points along a frayed line from x = a to x = b."""
    n = max(int(abs(b - a) / step), 1)
    return [(a + (b - a) * i / n, y + rng.uniform(-rough, rough)) for i in range(n + 1)]


def stroke(rng):
    """The body: a full start at the left, and dry bristles that run out at the right."""
    top = edge(rng, 26, LONG - 44, 9, 2.4)
    bottom = edge(rng, LONG - 60, 14, HIGH - 9, 2.4)
    right, y, out = [], 12, True
    while y < HIGH - 12:
        right.append((LONG - (rng.uniform(2, 22) if out else rng.uniform(36, 62)), y))
        y += rng.uniform(4, 9)
        out = not out
    left = [(4 + abs(y / HIGH - 0.55) * 26 + rng.uniform(-3, 3), y) for y in range(HIGH - 14, 12, -7)]
    return top + right + bottom + left


def draw(points, color, alpha=1.0):
    return f'<path fill="{color}" fill-opacity="{alpha}" d="M' + " L".join(f"{x:.1f} {y:.1f}" for x, y in points) + 'Z"/>'


def island(seed):
    rng = random.Random(seed)
    # Blood under the ink: it shows along the lower edge and at the dry end.
    under = [(x + 7, y + 6) for x, y in stroke(rng)]
    parts = [draw(under, BLOOD), draw(stroke(rng), INK, 0.96)]
    for _ in range(9):  # drops, only at the ends, where nothing is stretched
        x = rng.choice((rng.uniform(2, 20), rng.uniform(LONG - 34, LONG - 4)))
        y, r = rng.uniform(8, HIGH - 8), rng.uniform(1.2, 3.4)
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{BLOOD}"/>')
    return "".join(parts)


folder = sys.argv[1]
for name, seed in (("left", 4), ("center", 11), ("right", 23)):
    with open(f"{folder}/ink-{name}.svg", "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{LONG}" height="{HIGH}">{island(seed)}</svg>\n')
    middle = LONG - 2 * CAP  # GTK only draws the edges of a border-image, so this goes behind it
    with open(f"{folder}/ink-{name}-middle.svg", "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{middle}" height="{HIGH}" viewBox="{CAP} 0 {middle} {HIGH}" '
                f'preserveAspectRatio="none">{island(seed)}</svg>\n')
    with open(f"{folder}/ink-{name}-upright-middle.svg", "w", encoding="utf-8") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{HIGH}" height="{middle}" viewBox="0 {CAP} {HIGH} {middle}" '
                f'preserveAspectRatio="none"><g transform="translate({HIGH} 0) rotate(90)">{island(seed)}</g></svg>\n')
    with open(f"{folder}/ink-{name}-upright.svg", "w", encoding="utf-8") as f:  # for a bar at the side
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" width="{HIGH}" height="{LONG}">'
                f'<g transform="translate({HIGH} 0) rotate(90)">{island(seed)}</g></svg>\n')
