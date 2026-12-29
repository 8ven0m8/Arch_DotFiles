"""The theme called camouflage: colours taken from the picture on screen.

make(picture) gives the colours, save(picture) also writes them to themes/camouflage.css.
"""
import colorsys
import os
import re
import subprocess

FILE = os.path.expanduser("~/.config/waybar/themes/camouflage.css")


def hexa(rgb):
    return "#%02X%02X%02X" % tuple(round(min(max(v, 0), 1) * 255) for v in rgb)


def hsl(h, s, l):
    return hexa(colorsys.hls_to_rgb(h % 1, l, s))


def rgb(color):
    return [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def main_colors(picture):
    """[(how many pixels, red, green, blue)] of the picture's main colours."""
    out = subprocess.run(["magick", picture + "[0]", "-resize", "160x160!", "-alpha", "off",
                          "-colorspace", "sRGB", "-kmeans", "14", "-format", "%c", "histogram:info:-"],
                         capture_output=True, text=True, timeout=20, check=True).stdout
    found = [(int(n), *rgb(c)) for n, c in re.findall(r"(\d+): .*?(#[0-9A-F]{6})", out)]
    if not found:
        raise ValueError("no colours found in the picture")
    return found


def make(picture):
    from themes import contrast, mix
    found = main_colors(picture)

    def hue(c):
        return colorsys.rgb_to_hls(*c[1:])[0]

    def apart(a, b):
        return min(abs(a - b), 1 - abs(a - b))

    def score(c):  # colourful counts for more than common
        return (max(c[1:]) - min(c[1:])) * c[0] ** 0.15

    # Dark tints of the most common colour for the background.
    common = max(found, key=lambda c: c[0] * (0.05 + max(c[1:]) - min(c[1:])))
    base, _l, strength = colorsys.rgb_to_hls(*common[1:])
    tint = min(strength, 0.3)
    back, text = hsl(base, tint, 0.115), hsl(base, min(tint, 0.2), 0.88)

    def readable(color, wanted):
        k = 0
        while contrast(mix(color, "#FFFFFF", k), back) < wanted and k < 1:
            k += 0.04
        return mix(color, "#FFFFFF", k)

    best = max(found, key=score)
    if max(best[1:]) - min(best[1:]) < 0.03:  # a grey picture gets a grey theme
        accent, second = "#FFFFFF", hsl(base, 0, 0.75)
    else:
        def lively(c):
            h, l, s = colorsys.rgb_to_hls(*c[1:])
            pale = max(c[1:]) - min(c[1:]) < 0.1  # hardly any colour, so don't invent a strong one
            return readable(hsl(h, 0.35 if pale else min(max(s, 0.5), 0.85), min(max(l, 0.6), 0.72)), 6)
        accent = lively(best)
        others = [c for c in found if apart(hue(c), hue(best)) > 0.08 and max(c[1:]) - min(c[1:]) > 0.08]
        second = lively(max(others, key=score)) if others else mix(accent, text, 0.55)
    raised = hsl(base, tint, 0.2)

    def clear(color, alpha):
        return "rgba(%d, %d, %d, %s)" % (*(round(v * 255) for v in rgb(color)), alpha)

    active = readable(mix("#8FC98A", accent, 0.15), 6)
    return {
        "background": clear(back, 0.8), "second-background": clear(raised, 0.9), "text": text,
        "borders": hsl(base, min(tint, 0.15), 0.6), "focused": accent, "frame": accent,
        "focused2": second, "color1": active, "color2": active, "color3": active,
        "urgent": readable(mix("#F0606A", accent, 0.08), 4.5), "launcher-text": text,
        "launcher-highlight": mix(back, accent, 0.3), "launcher-background": hsl(base, tint, 0.08),
    }


def save(picture):
    colors = make(picture)
    with open(FILE + ".tmp", "w", encoding="utf-8") as f:
        f.write("/* Made by scripts/palette.py from the picture on screen. */\n"
                + "".join(f"@define-color {k} {v};\n" for k, v in colors.items()))
    os.replace(FILE + ".tmp", FILE)
    return colors
