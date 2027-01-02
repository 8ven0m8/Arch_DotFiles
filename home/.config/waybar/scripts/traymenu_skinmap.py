"""A second map for the clock tray, which a theme can bring along (Seireitei, in Bleach).

It needs two files in the theme's folder: map.txt, made by source/build_map.py there, and map.json
with its name, its colours and what is written on it. The place is lit like home is right now.
"""
import json
import os

import cairo
from gi.repository import Gdk

from traymenu import STYLE
from traymenu_sunmap import (CELL_H, CELL_W, DAYLIGHT, FONT_SIZE, LAND, Picture, mix, sun_height,
                             sun_position)

SKIN = os.path.dirname(STYLE) + "/skin/"
CHOICE = os.path.expanduser("~/.local/state/waybar-map")  # the name of the map shown last


def load():
    """The map of the theme that is on, or None."""
    try:
        return SkinMap()
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def chosen():
    try:
        with open(CHOICE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def choose(name):
    try:
        os.makedirs(os.path.dirname(CHOICE), exist_ok=True)
        with open(CHOICE, "w", encoding="utf-8") as f:
            f.write(name + "\n")
    except OSError:
        pass  # then it is only for now


class SkinMap(Picture):
    def __init__(self):
        with open(SKIN + "map.json", encoding="utf-8") as f:
            self.about = json.load(f)
        with open(SKIN + "map.txt", encoding="ascii") as f:
            levels, kinds = (part.strip("\n").split("\n") for part in f.read().split("\n%\n"))
        self.cells = [(row, col, int(level), kind)
                      for row, (line, what) in enumerate(zip(levels, kinds))
                      for col, (level, kind) in enumerate(zip(line, what)) if kind != "."]
        self.name, self.title = self.about["name"], self.about["title"]
        self.home = None  # (name, latitude, longitude)
        super().__init__(len(levels[0]), len(levels))

    def daylight(self):
        """0 at night to 1 in full daylight."""
        if not self.home:
            return 1
        height = sun_height(*self.home[1:], sun_position(self.now))
        return min(max((height + 18) / (18 + DAYLIGHT), 0), 1)

    def paint(self, cr):
        ctx = self.get_style_context()

        def color(name):
            found, c = ctx.lookup_color(name)
            if not found:
                c = Gdk.RGBA()
                c.parse(name)
            return c.red, c.green, c.blue

        back, day = color("background"), self.daylight()
        inks = {kind: color(name) for kind, name in self.about["colors"].items()}
        lamps, lamp = self.about.get("lamps", ""), color(self.about.get("lamp", "text"))

        cr.select_font_face("Iosevka Nerd Font", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(FONT_SIZE)
        font = cr.get_scaled_font()
        glyphs = {c: font.text_to_glyphs(0, 0, c, False)[0][0] for c in LAND}
        batches = {}  # what and how bright -> glyphs, because changing colour is the slow part
        for row, col, level, kind in self.cells:
            batches.setdefault((kind, level), []).append(
                (glyphs[LAND[level]], col * CELL_W, (row + 0.85) * CELL_H))
        for (kind, level), cells in batches.items():
            ink = mix(back, inks[kind], (0.22 + 0.78 * level / 9) * (0.68 + 0.32 * day))
            if kind in lamps:
                ink = mix(mix(back, lamp, 0.35 + 0.65 * level / 9), ink, day)
            cr.set_source_rgb(*ink)
            cr.show_glyphs(cells)

        for place in self.about["places"]:
            self.write(cr, place, color(place.get("color", "text")), back)

    def write(self, cr, place, ink, back):
        """The kanji of a place, and its name in small letters below."""
        x, y = place["at"][0] * self.width, place["at"][1] * self.height
        lines = [(place[key], font, size) for key, font, size in (
            ("kanji", self.about["font"], 15), ("name", "Iosevka Nerd Font", 11)) if key in place]
        sizes = []
        for text, font, size in lines:
            cr.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(size)
            sizes.append(cr.text_extents(text))
        wide, high = max(e.width for e in sizes) + 8, sum(e.height + 4 for e in sizes) + 2
        left = min(max(x - wide / 2, 0), self.width - wide)
        top = min(max(y - high / 2, 0), self.height - high)
        cr.rectangle(left, top, wide, high)
        cr.set_source_rgba(*back, 0.82)
        cr.fill()
        cr.set_source_rgb(*ink)
        for (text, font, size), e in zip(lines, sizes):
            cr.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(size)
            cr.move_to(left + wide / 2 - e.width / 2 - e.x_bearing, top + 3 - e.y_bearing)
            cr.show_text(text)
            top += e.height + 4
