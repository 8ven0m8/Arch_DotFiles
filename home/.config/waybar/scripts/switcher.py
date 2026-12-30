#!/usr/bin/python3
"""The previews for ALT+TAB. hypr/switcher.lua does the switching and starts this when needed.

It reads the file that switcher.lua writes, takes no keys or clicks, and leaves by itself after
three quiet minutes. The pictures of the windows come from grim and stay in memory.
"""
import ctypes
import fcntl
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import cairo
from gi.repository import Gio, GLib

import traymenu
from traymenu import label  # it also asks for the right versions of what follows
from gi.repository import Gdk, GdkPixbuf, Gtk, GtkLayerShell  # noqa: E402

FILE = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}") + "/waybar-switcher"
LIBC = ctypes.CDLL(None)
ICON, LEAVE_S = 20, 180
COLUMNS, ROWS = 5, 2  # at most; more workspaces scroll by
WIDTHS = {1: 380, 2: 380, 3: 380, 4: 308}  # of a preview, by how many there are
NARROW, GAP = 238, 14
SMALL, LARGE = 0.92, 0.985  # of a card's space: the others, and the chosen one
SPEED, DAMPING = 26, 0.85  # of the springs; with less damping they swing longer


def find_icon(name):
    """The icon of the app with this window class, or None."""
    def fits(app):
        ident = (app.get_id() or "").removesuffix(".desktop").lower()
        if (app.get_startup_wm_class() or "").lower() == name:
            return 3
        if name in (ident, ident.rsplit(".", 1)[-1]):
            return 2
        return int(os.path.basename(app.get_executable() or "").lower() == name)
    name = name.lower()
    if not name:
        return None
    if name.startswith("steam_app_"):
        return Gio.ThemedIcon.new("steam_icon_" + name.removeprefix("steam_app_"))
    apps = [a for a in Gio.AppInfo.get_all() if a.get_icon()]
    best = max(apps, key=lambda a: (fits(a), a.should_show()), default=None)
    return best.get_icon() if best and fits(best) else Gio.ThemedIcon.new(name)


def picture_of(window, width):
    """What a window looks like now, also on a hidden workspace, made as wide as it is shown."""
    try:
        data = subprocess.run(["grim", "-s", "1", "-t", "ppm", "-T", window, "-"], capture_output=True,
                              timeout=3).stdout
        _kind, size, _top, _rest = data[:40].split(b"\n", 3)
        w, h = map(int, size.split())
        pixels = data[len(data) - w * h * 3:]  # bytes: anything else is copied one number at a time
        full = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(pixels), GdkPixbuf.Colorspace.RGB, False, 8, w, h, w * 3)
        return full.scale_simple(max(width, 1), max(round(h * width / w), 1), GdkPixbuf.InterpType.BILINEAR)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError, GLib.Error):
        return None


def wallpaper(width, old):
    """(path, picture) of the wallpaper on show. old is what this returned before."""
    try:
        out = subprocess.run(["awww", "query"], capture_output=True, text=True, timeout=3).stdout
        path = out.strip().rsplit("image: ", 1)[1]
        return old if old[0] == path else (path, GdkPixbuf.Pixbuf.new_from_file_at_scale(path, width, -1, True))
    except (OSError, IndexError, subprocess.SubprocessError, GLib.Error):
        return old


class Spring:
    """A number that swings to where it should be, also when that changes on the way."""

    def __init__(self, at):
        self.at = self.to = at
        self.speed = 0.0

    def move(self, dt):
        """True while it is still moving."""
        steps = max(math.ceil(dt / 0.004), 1)
        for _ in range(steps):
            self.speed += ((self.to - self.at) * SPEED ** 2 - 2 * DAMPING * SPEED * self.speed) * dt / steps
            self.at += self.speed * dt / steps
        size = max(abs(self.to), 1)
        if abs(self.to - self.at) < 0.0005 * size and abs(self.speed) < 0.01 * size:
            self.at, self.speed = self.to, 0.0
            return False
        return True


class Workspace:
    def __init__(self, fields):
        self.name = fields[0]
        self.x, self.y, self.width, self.height = map(float, fields[1:5])
        self.windows = []
        self.drawn = None  # its preview, until something in it changes


class Window:
    def __init__(self, fields):
        self.id = fields[0]
        self.x, self.y, self.width, self.height = map(float, fields[1:5])
        self.floating, self.full = fields[5] == "1", fields[6] == "1"
        self.app, self.title = fields[7:9]


class Previews:
    def __init__(self):
        self.icons = {}  # window class: picture
        self.pictures = {}  # window: picture, kept to have something at once the next time
        self.paper = None, None  # path and picture of the wallpaper
        self.shown, self.cards, self.spaces = [], [], []  # what is on the screen now
        self.at = 0
        self.sizes = []  # a spring for each card
        self.frame = None  # four springs: the place and size of the frame around the chosen one
        self.ticking = 0
        self.last = 0
        self.round = 0  # counts the times it was shown, to drop pictures that come too late
        self.timer = 0
        self.pool = ThreadPoolExecutor(2)
        self.window = w = Gtk.Window()
        GtkLayerShell.init_for_window(w)
        GtkLayerShell.set_namespace(w, "waybar-switcher")
        GtkLayerShell.set_layer(w, GtkLayerShell.Layer.OVERLAY)
        for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):  # all of the screen, to dim what is behind
            GtkLayerShell.set_anchor(w, getattr(GtkLayerShell.Edge, edge), True)
        GtkLayerShell.set_exclusive_zone(w, -1)
        w.set_app_paintable(True)
        w.set_visual(w.get_screen().get_rgba_visual() or w.get_visual())
        w.connect("realize", lambda w: w.input_shape_combine_region(cairo.Region()))
        behind = Gtk.Box(name="behind")
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=GAP, halign=Gtk.Align.CENTER,
                            valign=Gtk.Align.CENTER)
        self.card.set_border_width(GAP)  # room for the frame to swing
        self.card.connect_after("draw", self.draw_frame)
        behind.pack_start(self.card, True, True, 0)
        w.add(behind)
        behind.show_all()
        Gtk.IconTheme.get_default().connect("changed", lambda *_: self.icons.clear())
        self.watch = Gio.File.new_for_path(FILE).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.watch.connect("changed", self.changed)
        self.read()

    def changed(self, _monitor, _file, _other, event):
        if event == Gio.FileMonitorEvent.CHANGES_DONE_HINT:
            self.read()

    def read(self):
        try:
            with open(FILE, encoding="utf-8", errors="replace") as f:
                what, *rest = f.read().split("\n")
            if what == "show":
                spaces = []
                for kind, *fields in (line.split("\t") for line in rest[1:] if line):
                    if kind == "workspace":
                        spaces.append(Workspace(fields))
                    else:
                        spaces[-1].windows.append(Window(fields))
                self.show(int(rest[0]) - 1, spaces)
            else:
                self.window.hide()
        except (OSError, ValueError, IndexError):
            self.window.hide()
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add_seconds(LEAVE_S, lambda: os._exit(0))

    # --- the cards ----------------------------------------------------------
    def show(self, at, spaces):
        opening = not self.window.get_visible()
        if opening:
            traymenu.load_css()  # the theme may have changed
        size = COLUMNS * ROWS
        first = min(max(at - size // 2, 0), max(len(spaces) - size, 0))
        now = [s.name for s in spaces[first:first + size]]
        if opening or now != self.shown:
            self.shown = now
            self.build(spaces[first:first + size])
        for i, card in enumerate(self.cards):
            style = card.get_style_context()
            (style.add_class if i == at - first else style.remove_class)("chosen")
            self.sizes[i].to = LARGE if i == at - first else SMALL
        self.at = at - first
        self.window.show()
        self.animate()
        if opening:
            self.round += 1
            self.fetch(spaces)

    def build(self, spaces):
        for w in self.card.get_children():
            w.destroy()
        self.cards, self.spaces = [], spaces
        self.sizes = [Spring(SMALL) for _ in spaces]
        self.frame = None
        self.width = WIDTHS.get(len(spaces), NARROW)
        columns = COLUMNS if len(spaces) != 6 else 3
        for start in range(0, len(spaces), columns):
            row = Gtk.Box(halign=Gtk.Align.CENTER, spacing=GAP)
            for space in spaces[start:start + columns]:
                card = self.preview(space)
                card.connect("draw", self.resize, self.sizes[len(self.cards)])
                self.cards.append(card)
                row.pack_start(card, False, False, 0)
            self.card.pack_start(row, False, False, 0)
        self.card.show_all()

    def preview(self, space):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, name="space")
        area = Gtk.DrawingArea(name="preview")
        area.set_size_request(self.width, round(self.width * space.height / space.width))
        area.connect("draw", self.draw, space)
        card.pack_start(area, False, False, 0)
        line = Gtk.Box(spacing=8, name="line")
        number = Gtk.Label(label=space.name, name="number")
        line.pack_start(number, False, False, 0)
        apps = list(dict.fromkeys(w.app for w in space.windows))
        for app in apps[:4]:
            line.pack_start(Gtk.Image.new_from_surface(self.icon(app, ICON)), False, False, 0)
        title = label(space.windows[0].title or space.windows[0].app, expand=True)
        title.set_max_width_chars(1)  # as wide as there is room, never wider
        line.pack_start(title, True, True, 0)
        card.pack_start(line, False, False, 0)
        return card

    # --- the movement -------------------------------------------------------
    def animate(self):
        if not self.ticking:
            self.last = 0
            self.ticking = self.window.add_tick_callback(self.tick)

    def tick(self, _window, clock):
        now = clock.get_frame_time() / 1e6
        dt, self.last = min(now - self.last, 0.05) if self.last else 0.0, now
        box, chosen = self.card.get_allocation(), self.cards[self.at].get_allocation()
        if chosen.width <= 1:
            return True  # not laid out yet
        dx, dy = chosen.width * (1 - LARGE) / 2, chosen.height * (1 - LARGE) / 2
        place = (chosen.x - box.x + dx, chosen.y - box.y + dy, chosen.width - 2 * dx, chosen.height - 2 * dy)
        if not self.frame:
            self.frame = [Spring(v) for v in place]
        for spring, v in zip(self.frame, place):
            spring.to = v
        moving = [spring.move(dt) for spring in self.sizes + self.frame]
        self.card.queue_draw()
        if any(moving) or not dt:
            return True
        self.ticking = 0  # nothing moves, so use no power
        return False

    @staticmethod
    def resize(card, cr, spring):
        """Before a card is drawn: make it smaller, around its middle."""
        cr.translate(card.get_allocated_width() * (1 - spring.at) / 2, card.get_allocated_height() * (1 - spring.at) / 2)
        cr.scale(spring.at, spring.at)
        return False

    def draw_frame(self, box, cr):
        if self.frame:
            x, y, w, h = (spring.at for spring in self.frame)
            c = box.get_style_context().lookup_color("focused")[1]
            cr.set_source_rgb(c.red, c.green, c.blue)
            cr.set_line_width(4)
            cr.rectangle(x + 1, y + 1, w - 2, h - 2)
            cr.stroke()
        return False

    def icon(self, name, size):
        if (name, size) not in self.icons:
            scale, theme = self.window.get_scale_factor(), Gtk.IconTheme.get_default()
            found = None
            for icon in (find_icon(name), Gio.ThemedIcon.new("application-x-executable")):
                info = icon and theme.lookup_by_gicon_for_scale(icon, size, scale, Gtk.IconLookupFlags.FORCE_SIZE)
                try:
                    found = info and info.load_surface(None)
                except GLib.Error:
                    pass
                if found:
                    break
            self.icons[name, size] = found
        return self.icons[name, size]

    # --- the pictures -------------------------------------------------------
    def fetch(self, spaces):
        this, scale = self.round, self.window.get_scale_factor()
        here = {w.id for s in spaces for w in s.windows}
        self.pictures = {k: v for k, v in self.pictures.items() if k in here}

        def arrived(window, picture):
            if picture and this == self.round:
                self.pictures[window] = Gdk.cairo_surface_create_from_pixbuf(picture, 1, None)
                for s in self.spaces:
                    if any(w.id == window for w in s.windows):
                        s.drawn = None
                self.card.queue_draw()
            return False

        def paper():
            found = wallpaper(max(WIDTHS.values()) * scale, self.paper)
            if found != self.paper:
                GLib.idle_add(self.set_paper, found)

        def job(window, width):
            if this == self.round and self.window.get_visible():
                picture = picture_of(window, width)
                GLib.idle_add(arrived, window, picture)
        first = next((i for i, c in enumerate(self.cards) if c.get_style_context().has_class("chosen")), 0)
        self.pool.submit(paper)
        spaces = [s for s in spaces if s.name in self.shown]
        # The chosen workspace first, then its neighbours
        for s in sorted(spaces, key=lambda s: abs(spaces.index(s) - first)):
            for w in s.windows:
                self.pool.submit(job, w.id, round(w.width * self.width / s.width * scale))
        self.pool.submit(LIBC.malloc_trim, 0)  # give the memory of the full pictures back

    def set_paper(self, picture):
        self.paper = picture
        for s in self.spaces:
            s.drawn = None
        self.card.queue_draw()
        return False

    def draw(self, area, cr, space):
        """Paint the preview. It is put together only once, because this runs for every frame."""
        width, height = area.get_allocated_width(), area.get_allocated_height()
        if not space.drawn:
            space.drawn = area.get_window().create_similar_surface(cairo.CONTENT_COLOR, width, height)
            self.compose(area, cairo.Context(space.drawn), space, width, height)
        cr.set_source_surface(space.drawn, 0, 0)
        cr.paint()
        return False

    def compose(self, area, cr, space, width, height):
        style = area.get_style_context()

        def ink(name, alpha=1.0):
            c = style.lookup_color(name)[1]
            cr.set_source_rgba(c.red, c.green, c.blue, alpha)

        def picture(p, x, y, w, h):
            """Fill the space, cutting off what is too much."""
            pw, ph = p.get_width(), p.get_height()
            k = max(w / pw, h / ph)
            cr.save()
            cr.rectangle(x, y, w, h)
            cr.clip()
            cr.translate(x + (w - pw * k) / 2, y + (h - ph * k) / 2)
            cr.scale(k, k)
            cr.set_source_surface(p, 0, 0)
            cr.paint()
            cr.restore()

        cr.rectangle(0, 0, width, height)
        cr.clip()
        ink("second-background")
        cr.paint()
        if self.paper[1]:
            picture(Gdk.cairo_surface_create_from_pixbuf(self.paper[1], 1, None), 0, 0, width, height)
        k = width / space.width
        # Floating windows are above the others, a fullscreen one is above all, the last used on top.
        for w in sorted(reversed(space.windows), key=lambda w: (w.full, w.floating)):
            x, y, ww, hh = (w.x - space.x) * k, (w.y - space.y) * k, w.width * k, w.height * k
            if w.id in self.pictures:
                picture(self.pictures[w.id], x, y, ww, hh)
            else:
                ink("background")
                cr.rectangle(x, y, ww, hh)
                cr.fill()
                sign = self.icon(w.app, 32)
                if sign and min(ww, hh) > 32:
                    cr.set_source_surface(sign, x + (ww - 32) / 2, y + (hh - 32) / 2)
                    cr.paint()
            if len(space.windows) > 1:
                ink("borders", 0.7)
                cr.set_line_width(1)
                cr.rectangle(x + 0.5, y + 0.5, ww - 1, hh - 1)
                cr.stroke()


def main():
    lock = open(FILE + ".pid", "a+", encoding="utf-8")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # already running
    lock.truncate(0)
    lock.write(str(os.getpid()))
    lock.flush()
    traymenu.load_css()
    previews = Previews()  # noqa: F841 (it has to stay)
    Gtk.main()


if __name__ == "__main__":
    sys.exit(main())
