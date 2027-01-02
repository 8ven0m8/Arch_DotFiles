#!/usr/bin/python3
"""Pre-render the lock screen's animated Arch logo as Pango text frames.

Run again after changing anything here:  ./make-frames.py [ten colours and the background]
hyprlock.conf plays the result through frame.sh.
"""
import math
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO = "/usr/share/pixmaps/archlinux-logo.svg"
OWN_LOGO = ""  # a theme can bring its own, which keeps its shape
FRAMES = 48  # must match frame.sh
COLS, ROWS = 92, 37
BACKGROUND = "#2C2A24"  # same as hyprlock.conf
RAMP = ":+osyhdmNM"
# Dim brown through the bar's orange to cream, one colour per brightness step.
SHADES = ["#5E5445", "#6E5F4A", "#80674B", "#956F4D", "#AC7A50", "#C48654", "#D08B57", "#D9A578",
          "#DDBF9E", "#DDD5C4"]
if len(sys.argv) >= len(SHADES) + 2:  # themes.py passes the theme's colours, and maybe a logo
    *SHADES, BACKGROUND = sys.argv[1:len(SHADES) + 2]
    OWN_LOGO = "".join(sys.argv[len(SHADES) + 1 + 1:])


def logo_mask():
    """The character cells (x, y) that the logo covers."""
    if OWN_LOGO:
        raw = subprocess.run(  # a character is about twice as high as it is wide
            ["magick", "-background", "none", "-density", "300", OWN_LOGO, "-alpha", "extract", "-trim", "+repage",
             "-resize", "205%x100%", "-resize", f"{COLS}x{ROWS}", "-gravity", "center", "-background", "black",
             "-extent", f"{COLS}x{ROWS}", "-depth", "8", "gray:-"], capture_output=True, check=True).stdout
        assert len(raw) == COLS * ROWS, "unexpected logo size"
        return {(x, y) for y in range(ROWS) for x in range(COLS) if raw[y * COLS + x] > 120}
    raw = subprocess.run(
        ["magick", "-background", "none", "-density", "600", LOGO, "-alpha", "extract", "-trim",
         "+repage", "-resize", f"{COLS}x{ROWS}!", "-depth", "8", "gray:-"],
        capture_output=True, check=True).stdout
    assert len(raw) == COLS * ROWS, "unexpected logo size"
    inside = {(x, y) for y in range(ROWS) for x in range(COLS) if raw[y * COLS + x] > 90}
    # Keep only what is joined to the top of the A, which drops the small "TM".
    keep, todo = set(), [min(inside, key=lambda c: c[1])]
    while todo:
        x, y = cell = todo.pop()
        if cell in inside and cell not in keep:
            keep.add(cell)
            todo += [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
    return keep


def frame(mask, grain, t):
    """t runs 0 to 1. Every wave completes whole cycles, so the loop has no jump."""
    lines = []
    for y in range(ROWS):
        line, run, shade = "", "", None
        for x in range(COLS):
            char, now = " ", shade
            if (x, y) in mask:
                u, v = x / COLS, y / ROWS
                sweep = (0.5 + 0.5 * math.sin(2 * math.pi * (0.55 * u + 0.9 * v - t))) ** 5
                ripple = 0.5 + 0.5 * math.sin(2 * math.pi * (2.2 * u - 1.3 * v + 2 * t))
                glint = 0.5 + 0.5 * math.sin(2 * math.pi * (grain[y][x] + 3 * t))
                level = 0.12 + 0.66 * sweep + 0.16 * ripple + 0.12 * glint
                step = min(int(level * len(RAMP)), len(RAMP) - 1)
                char, now = RAMP[step], SHADES[step]
            if now != shade:
                line += f'<span foreground="{shade}">{run}</span>' if shade else run
                run, shade = "", now
            run += char
        lines.append(line + (f'<span foreground="{shade}">{run}</span>' if shade else run))
    # hyprlock trims leading spaces, which would shift the first line, so start with an
    # invisible character. The font features stop "==" and "->" joining into one shape.
    lines[0] = f'<span foreground="{BACKGROUND}">.</span>' + lines[0][1:]
    return '<span font_features="calt=0,liga=0">' + "\n".join(lines) + "</span>"


def main():
    rng = random.Random(7)
    mask = logo_mask()
    grain = [[rng.random() for _ in range(COLS)] for _ in range(ROWS)]
    os.makedirs(HERE + "/frames", exist_ok=True)
    for i in range(FRAMES):
        with open(f"{HERE}/frames/{i}.txt", "w") as f:
            f.write(frame(mask, grain, i / FRAMES))


if __name__ == "__main__":
    main()
