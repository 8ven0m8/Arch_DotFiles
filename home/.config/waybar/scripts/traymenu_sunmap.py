"""ASCII world map for the clock panel, shaded by where the sun is up right now.

worldmap.txt holds the land: one digit per cell, 0 for sea to 9 for all land. It was
made from Natural Earth's 1:50m coastline, which is in the public domain.
"""
import math
import os
from datetime import datetime, timedelta, timezone

import cairo
from gi.repository import GLib, Gtk

from traymenu import beside_bar, button, label
from traymenu_weather import WeatherEvents

FADE_MS = 260
CELL_W, CELL_H, FONT_SIZE = 4, 8, 8  # Iosevka is exactly half as wide as it is tall
TOP = 250 / 3                        # latitude of the map's upper edge
SHADES = 24
SUNRISE = -0.833                     # sun's height at sunrise: its upper rim, bent by the air
DAYLIGHT = 12                        # sun's height in degrees where full daylight colour starts
LAND = ".:-=+*o#%@"
PIN, HOME, SUN = "\U000f0765", "\U000f02dc", "\U000f0599"


def sun_position(when):
    """(latitude, longitude) where the sun is straight overhead, good to about 0.02 degrees."""
    d = (when - datetime(2000, 1, 1, 12, tzinfo=timezone.utc)).total_seconds() / 86400
    g = math.radians(357.529 + 0.98560028 * d)
    mean = 280.459 + 0.98564736 * d
    ecliptic = math.radians(mean + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    tilt = math.radians(23.439 - 0.00000036 * d)
    ascension = math.degrees(math.atan2(math.cos(tilt) * math.sin(ecliptic), math.cos(ecliptic)))
    sidereal = 280.46062 + 360.98564737 * d
    return (math.degrees(math.asin(math.sin(tilt) * math.sin(ecliptic))),
            (ascension - sidereal + 180) % 360 - 180)


def sun_height(lat, lon, sun):
    """Degrees above the horizon; negative at night."""
    a, b = math.radians(lat), math.radians(sun[0])
    s = (math.sin(a) * math.sin(b)
         + math.cos(a) * math.cos(b) * math.cos(math.radians(lon - sun[1])))
    return math.degrees(math.asin(min(max(s, -1), 1)))


def next_change(lat, lon, now):
    """("Sunrise" or "Sunset", when) within a day, or None near the poles."""
    up = sun_height(lat, lon, sun_position(now)) > SUNRISE
    for minute in range(1, 1441):
        when = now + timedelta(minutes=minute)
        if (sun_height(lat, lon, sun_position(when)) > SUNRISE) != up:
            return ("Sunset" if up else "Sunrise"), when
    return None


def mix(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


class Picture(Gtk.DrawingArea):
    """A map made of characters, which paint() draws."""

    def __init__(self, cols, rows):
        super().__init__()
        self.cols, self.rows = cols, rows
        self.width, self.height = cols * CELL_W, rows * CELL_H
        self.set_size_request(self.width, self.height)
        self.now = datetime.now(timezone.utc)
        self.picture = None  # the drawn map, kept so that sliding doesn't redraw it
        self.connect("draw", self.on_draw)
        self.connect("style-updated", lambda *_: self.redraw())

    def redraw(self):
        self.picture = None
        self.queue_draw()

    def prepare(self, window):
        """Draw the map ahead of time. window is any window on the same screen."""
        self.scale = window.get_scale_factor()
        self.picture = window.create_similar_image_surface(
            cairo.FORMAT_ARGB32, self.width * self.scale, self.height * self.scale, self.scale)
        self.paint(cairo.Context(self.picture))

    def on_draw(self, _w, cr):
        if not self.picture or self.scale != self.get_scale_factor():
            self.prepare(self.get_window())
        cr.set_source_surface(self.picture, 0, 0)
        cr.paint()
        return False


class SunMap(Picture):
    def __init__(self):
        with open(os.path.join(os.path.dirname(__file__), "worldmap.txt"), encoding="ascii") as f:
            self.land = [[int(c) for c in line.strip()] for line in f]
        self.step = 360 / len(self.land[0])  # degrees per column; a row is twice that
        self.places = []  # (name, latitude, longitude, is home)
        super().__init__(len(self.land[0]), len(self.land))

    def spot(self, lat, lon):
        x = (lon + 180) / 360 * self.width
        y = (TOP - lat) / (2 * self.step) * CELL_H
        return x, min(max(y, 0), self.height)

    def paint(self, cr):
        ctx = self.get_style_context()

        def color(name):
            c = ctx.lookup_color(name)[1]
            return c.red, c.green, c.blue

        back, text, accent = color("background"), color("text"), color("focused")
        night, day = mix(back, color("borders"), 0.7), mix(text, (1, 1, 1), 0.25)
        twilight = accent
        if max(accent) - min(accent) < 0.1:  # a white accent would look like daylight
            twilight = mix(night, day, 0.45)
        sun = sun_position(self.now)

        def shade(height):
            """Night, then the twilight colour at the horizon, then daylight."""
            if height < 0:
                return mix(night, twilight, max(1 + height / 18, 0))
            return mix(twilight, day, min(height / DAYLIGHT, 1))

        cr.select_font_face("Iosevka Nerd Font", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(FONT_SIZE)
        font = cr.get_scaled_font()
        glyphs = {c: font.text_to_glyphs(0, 0, c, False)[0][0] for c in LAND}
        batches = {}  # colour -> glyphs, because changing colour is the slow part
        for row, line in enumerate(self.land):
            lat = TOP - (row + 0.5) * 2 * self.step
            for col, land in enumerate(line):
                height = sun_height(lat, (col + 0.5) * self.step - 180, sun)
                light = min(max((height + 18) / (18 + DAYLIGHT), 0), 1)  # 0 full night, 1 full day
                level = round(light * (SHADES - 1))
                if land >= 3:
                    # Darker places get thinner characters as well as darker colours.
                    char = LAND[min(int(3 + light * 4.5 + land / 4), 9)]
                elif (row + col) % 2:
                    continue
                else:
                    char = "."
                batches.setdefault((level, land >= 3), []).append(
                    (glyphs[char], col * CELL_W, (row + 0.85) * CELL_H))
        for (level, land), cells in batches.items():
            ink = shade(level / (SHADES - 1) * (18 + DAYLIGHT) - 18)
            cr.set_source_rgb(*(ink if land else mix(back, ink, 0.15 + 0.4 * level / (SHADES - 1))))
            cr.show_glyphs(cells)

        self.draw_places(cr, back, text, color("color1"))
        self.draw_icon(cr, SUN, *self.spot(*sun), 22, accent, back)

    def draw_icon(self, cr, icon, x, y, size, ink, back):
        cr.set_font_size(size)
        e = cr.text_extents(icon)
        x = min(max(x, e.width / 2 + 2), self.width - e.width / 2 - 2)
        cr.move_to(x - e.width / 2 - e.x_bearing, y - e.height / 2 - e.y_bearing)
        cr.text_path(icon)
        cr.set_source_rgb(*back)  # an outline, to stand out from the characters
        cr.set_line_width(4)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke_preserve()
        cr.set_source_rgb(*ink)
        cr.fill()

    def draw_places(self, cr, back, text, home_ink):
        spots = [(name, *self.spot(lat, lon), home) for name, lat, lon, home in self.places]
        taken = [(x - 7, y - 7, x + 7, y + 7) for _n, x, y, _h in spots]
        cr.set_font_size(12)
        for name, x, y, home in spots:
            w = cr.text_extents(name).x_advance
            for left, top in ((x + 9, y - 7), (x - 9 - w, y - 7), (x - w / 2, y - 22),
                              (x - w / 2, y + 8)):
                box = (left - 2, top, left + w + 2, top + 14)
                if (box[0] >= 0 and box[2] <= self.width and box[1] >= 0
                        and box[3] <= self.height
                        and not any(box[0] < t[2] and t[0] < box[2] and box[1] < t[3]
                                    and t[1] < box[3] for t in taken)):
                    taken.append(box)
                    cr.rectangle(box[0], box[1], box[2] - box[0], 14)
                    cr.set_source_rgba(*back, 0.8)
                    cr.fill()
                    cr.set_source_rgb(*(home_ink if home else text))
                    cr.move_to(left, top + 11)
                    cr.show_text(name)
                    break  # no free side: the pin stays without a name
        for _name, x, y, home in spots:
            self.draw_icon(cr, HOME if home else PIN, x, y, 15 if home else 11,
                           home_ink if home else text, back)


class SunMapCard(Gtk.EventBox):
    """The map with its frame, title and legend, and the weather and events below it."""

    def __init__(self, clock_text, open_app):
        super().__init__()
        self.clock_text = clock_text
        self.zone = None
        self.connect("button-press-event", lambda *_: True)  # a click here must not close it
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, name="card")
        beside_bar(card, 10)
        card.set_margin_start(0)
        card.set_margin_end(0)
        self.add(card)
        head = Gtk.Box()
        self.title = label(SUN + "  Daylight now", "title", expand=True)
        head.pack_start(self.title, True, True, 4)
        self.change = label("", "dim")
        head.pack_end(self.change, False, False, 4)
        card.pack_start(head, False, False, 4)
        card.pack_start(Gtk.Separator(), False, False, 0)
        self.map = SunMap()
        import traymenu_skinmap  # here, because it builds on this file
        self.skinmap = traymenu_skinmap
        self.other = traymenu_skinmap.load()  # a second map, if the theme brings one
        self.maps = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=FADE_MS)
        self.maps.add(self.map)
        card.pack_start(self.maps, False, False, 0)
        self.picks = []
        if self.other:
            self.maps.add(self.other)
            both = Gtk.Box()
            for text, is_other in (("World", False), (self.other.name, True)):
                pick = button(text, lambda o=is_other: self.show_other(o), "small")
                pick.set_can_focus(False)  # the arrow keys belong to the days below
                self.picks.append(pick)
                both.pack_start(pick, False, False, 0)
            key = label("M", "key")
            key.set_margin_start(6)
            both.pack_start(key, False, False, 0)
            head.pack_end(both, False, False, 8)
            self.maps.show_all()  # a stack only turns to what is visible
            self.show_other(traymenu_skinmap.chosen() == self.other.name, save=False)
        self.below = WeatherEvents(clock_text, open_app)
        card.pack_start(self.below, True, True, 0)  # the day cards take any spare height
        GLib.timeout_add_seconds(30, lambda: (self.refresh(), True)[1])
        GLib.timeout_add_seconds(600, self.below.load_weather)

    def showing_other(self):
        return bool(self.other) and self.maps.get_visible_child() is self.other

    def show_other(self, on, save=True):
        """Turn to the theme's own map, or back to the world."""
        self.maps.set_visible_child(self.other if on else self.map)
        self.title.set_markup(self.other.title if on else SUN + "  Daylight now")
        for pick, is_other in zip(self.picks, (False, True)):
            style = pick.get_style_context()
            (style.add_class if is_other == on else style.remove_class)("chosen")
        if save:
            self.skinmap.choose(self.other.name if on else "World")

    def switch(self):
        """The M key. Returns whether there is anything to switch."""
        if self.other:
            self.show_other(not self.showing_other())
        return bool(self.other)

    def prepare(self, window):
        self.maps.get_visible_child().prepare(window)

    def set_places(self, home, places, zone):
        """home and places are (name, latitude, longitude); home may be None."""
        self.home, self.zone = home, zone
        if home:
            self.below.set_place(*home)
        self.map.places = ([(*home, True)] if home else []) + [
            (*p, False) for p in places if not home or p[1:] != home[1:]]
        self.refresh()

    def refresh(self):
        self.map.now = now = datetime.now(timezone.utc)
        found = self.home and next_change(*self.home[1:], now)
        self.change.set_text(
            f"{found[0]} in {self.home[0]} at {self.clock_text(found[1].astimezone(self.zone))}"
            if found else "")
        self.map.redraw()
        if self.other:
            self.other.now, self.other.home = now, self.home
            self.other.redraw()
