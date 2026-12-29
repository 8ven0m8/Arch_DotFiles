"""The ASCII turntable in the media card.

The record spins up and coasts down with the music, its label is the album cover,
and the needle moves inwards as the song goes on.
"""
import math
import random

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

CELL_W, CELL_H, FONT_SIZE = 4, 8, 8  # Iosevka is exactly half as wide as it is tall
FRAME_MS = 66
TURN = math.radians(120)     # per second, at full speed
LABEL, HOLE = 0.42, 0.035    # sizes as a share of the record's radius
RAMP = ".:-=+*o#%@"
SHADES = 10
ART_SIZE = 48


class Turntable(Gtk.DrawingArea):
    def __init__(self):
        super().__init__()
        self.playing = False
        self.progress = 0.0   # how far into the song, 0 to 1
        self.speed = 0.0      # 0 stopped, 1 full speed
        self.arm = 0.0        # 0 parked, 1 on the record
        self.angle = 0.0
        self.timer = 0
        self.grid = None      # (width, height) the cells below were made for
        self.art = None
        self.glyphs = {}
        self.connect("draw", self.on_draw)
        self.connect("unmap", lambda *_: self.stop())
        self.connect("map", lambda *_: self.start())

    # --- input ----------------------------------------------------------------
    def set_playing(self, playing):
        self.playing = playing
        self.start()

    def set_progress(self, progress):
        self.progress = min(max(progress, 0.0), 1.0)
        if not self.timer:
            self.queue_draw()

    def set_art(self, pixbuf):
        """Album cover for the label, as rows of coarse colours."""
        self.art = None
        if pixbuf:
            small = pixbuf.scale_simple(ART_SIZE, ART_SIZE, GdkPixbuf.InterpType.BILINEAR)
            data, stride, n = small.get_pixels(), small.get_rowstride(), small.get_n_channels()
            # Few colour steps, so that many characters can be drawn in one go.
            # Lifted a little, or a dark cover would vanish on the dark record.
            self.art = [[tuple(0.2 + 0.8 * round(data[y * stride + x * n + c] / 255 * 7) / 7
                               for c in range(3))
                         for x in range(ART_SIZE)] for y in range(ART_SIZE)]
        self.queue_draw()

    # --- motion ---------------------------------------------------------------
    def start(self):
        if not self.timer and self.get_mapped():
            self.last = GLib.get_monotonic_time()
            self.timer = GLib.timeout_add(FRAME_MS, self.step)

    def stop(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def step(self):
        now = GLib.get_monotonic_time()
        dt = min((now - self.last) / 1e6, 0.2)
        self.last = now
        target = 1.0 if self.playing else 0.0
        # The needle lands before the record is at full speed, and a record coasts to a stop.
        self.arm += max(min(target - self.arm, dt / 0.45), -dt / 0.45)
        self.speed += (target - self.speed) * min(dt / (0.35 if self.playing else 0.6), 1)
        self.angle = (self.angle + TURN * self.speed * dt) % math.tau
        self.queue_draw()
        if not self.playing and self.speed < 0.01 and self.arm == 0:
            self.speed = 0.0
            self.timer = 0
            return False  # nothing moves while paused, so use no power
        return True

    # --- drawing --------------------------------------------------------------
    def layout(self, width, height):
        """Work out once what never changes: where each cell lies on the record."""
        self.grid = (width, height)
        self.radius = min(height / 2 - 4, width / 2 - 22)
        self.cx, self.cy = self.radius + 6, height / 2
        rng = random.Random(3)
        # Every groove has its own faint texture, which is what shows the turning.
        rings = int(self.radius / 5) + 1
        texture = [[rng.random() for _ in range(48)] for _ in range(rings)]
        self.cells = []
        for row in range(int(height // CELL_H)):
            for col in range(int(width // CELL_W)):
                x, y = (col + 0.5) * CELL_W, (row + 0.5) * CELL_H
                dx, dy = (x - self.cx) / self.radius, (y - self.cy) / self.radius
                r = math.hypot(dx, dy)
                if r > 1:
                    continue
                a = math.atan2(dy, dx)
                ring = int(r * self.radius / 5)
                # Light falls from the top left and does not turn with the record.
                sheen = max(math.cos(2 * (a - math.radians(225))), 0) ** 6
                gap = any(abs(r - g) < 0.012 for g in (0.55, 0.72, 0.86))
                self.cells.append((col * CELL_W, (row + 0.85) * CELL_H, dx, dy, r, a, sheen,
                                   gap, texture[ring]))

    def on_draw(self, _w, cr):
        width, height = self.get_allocated_width(), self.get_allocated_height()
        if self.grid != (width, height):
            self.layout(width, height)
        cr.select_font_face("Iosevka Nerd Font", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(FONT_SIZE)
        ctx = self.get_style_context()

        def color(name):
            c = ctx.lookup_color(name)[1]
            return c.red, c.green, c.blue

        dark, light = color("second-background"), color("text")
        accent, frame = color("focused"), color("borders")
        shades = [tuple(d + (l - d) * i / (SHADES - 1) for d, l in zip(dark, light))
                  for i in range(SHADES)]
        batches = {}  # colour -> glyphs, because changing colour is the slow part

        def put(char, x, y, ink):
            if char not in self.glyphs:
                self.glyphs[char] = cr.get_scaled_font().text_to_glyphs(0, 0, char, False)[0][0]
            batches.setdefault(ink, []).append((self.glyphs[char], x, y))

        cos, sin = math.cos(-self.angle), math.sin(-self.angle)
        steps = 48 / math.tau
        for x, y, dx, dy, r, a, sheen, gap, texture in self.cells:
            if r < HOLE:
                continue
            if r < LABEL:
                u, v = dx * cos - dy * sin, dx * sin + dy * cos
                if r > LABEL - 0.03:
                    put("o", x, y, accent)
                elif self.art:
                    k = ART_SIZE / (2 * LABEL)
                    ink = self.art[min(int((v + LABEL) * k), ART_SIZE - 1)][
                        min(int((u + LABEL) * k), ART_SIZE - 1)]
                    put(RAMP[4 + int(sum(ink) / 3 * 5)], x, y, ink)
                else:  # no cover: a two-tone label, so the turning still shows
                    put("#" if u > 0 else "=", x, y, accent if u > 0 else frame)
                continue
            turned = a - self.angle
            level = 0.16 + 0.16 * texture[int(turned * steps) % 48] + 0.55 * sheen
            level += 0.14 * max(math.cos(3 * turned), 0) ** 4
            if gap:
                level *= 0.4
            elif r > 0.965:
                level += 0.25
            level = min(level, 0.99)
            put(RAMP[int(level * len(RAMP))], x, y, shades[int(level * SHADES)])

        self.draw_arm(put, light, accent, frame, width)
        for ink, glyphs in batches.items():
            cr.set_source_rgb(*ink)
            cr.show_glyphs(glyphs)

        return False

    def draw_arm(self, put, light, accent, frame, width):
        px, py = width - 16, self.cy - self.radius + 14
        dx, dy = self.cx - px, self.cy - py
        away = math.hypot(dx, dy)
        length = away * 0.82

        def swing(r):
            """The arm's angle that puts the needle at radius r from the centre."""
            c = (away * away + length * length - r * r) / (2 * away * length)
            return math.atan2(dy, dx) - math.acos(min(max(c, -1), 1))

        parked = swing(self.radius * 1.2)
        playing = swing(self.radius * (0.93 - (0.93 - LABEL - 0.07) * self.progress))
        ease = self.arm * self.arm * (3 - 2 * self.arm)
        a = parked + (playing - parked) * ease
        ux, uy = math.cos(a), math.sin(a)
        slope = abs(uy) / max(abs(ux), 1e-6)
        char = "|" if slope > 2.6 else "-" if slope < 0.4 else "/" if ux * uy < 0 else "\\"

        def spot(x, y, ch, ink):
            put(ch, x // CELL_W * CELL_W, (y // CELL_H + 0.85) * CELL_H, ink)

        for i in range(int(length / 3)):
            x, y = px + ux * i * 3, py + uy * i * 3
            spot(x, y, char, light)
            spot(x + CELL_W, y, char, light)
        for ox in (-6, -2, 2, 6):  # needle head
            for oy in (-4, 4):
                spot(px + ux * length + ox, py + uy * length + oy, "#", accent)
        for ox in range(-10, 11, 4):  # pivot
            for oy in (-8, 0, 8):
                if abs(ox) + abs(oy) < 16:
                    spot(px + ox, py + oy, "@", frame)
