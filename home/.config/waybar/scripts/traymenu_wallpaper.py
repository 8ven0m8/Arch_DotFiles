"""Wallpaper panel for traymenu.py: folders, and beside them a card with the pictures and
controls. The work is done by wallpaper.py.

Keyboard: the arrows move through both cards, Enter chooses, Esc closes.
"""
import hashlib
import os
import threading
from concurrent.futures import ThreadPoolExecutor

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

import themes
import wallpaper
from traymenu import BAR, SLIDE_MS, KeyPanel, beside_bar, button, control_lines, key_hints, label, load_css

COLUMNS, ROWS = 4, 4  # of the pictures on show; more can be scrolled to
THUMB = (132, 78)
SIDE_SLIDE_MS = 240
THUMBS = os.path.expanduser("~/.cache/waybar-wallpapers")
SPEEDS = ((0.5, "0.5s"), (1, "1s"), (2, "2s"), (3, "3s"), (5, "5s"))
TIMES = ((0, "Off"), (5, "5m"), (15, "15m"), (30, "30m"), (60, "1h"), (180, "3h"))


def pretty(name):
    return name.replace("-", " ").replace("_", " ").strip()


class WallpaperPanel(KeyPanel):
    title = "\U000f0e09  Wallpaper"
    side = "left"  # its name is on the left of the bar
    has_scan = False
    has_switch = False
    footer = None
    max_height = 800

    def __init__(self):
        super().__init__()
        self.thumbs = {}  # path: picture, or None while it is being made
        self.areas = {}  # path: where it is drawn
        self.busy = False
        self.scrolled = {}  # folder: how far its pictures are scrolled
        self.add_side()
        self.side_box.get_style_context().add_class("keys")
        self._refresh()
        GLib.idle_add(self.focus_start)
        GLib.timeout_add_seconds(2, lambda: (self.queue_refresh(), True)[1])

    # --- the card with pictures and controls, right of the folders ----------
    def add_side(self):
        self.side_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, name="card")
        first = BAR == "right"  # then this card is left of the folders
        down = self.revealer.get_valign()
        shield = Gtk.EventBox(valign=down)
        shield.connect("button-press-event", lambda *_: True)  # a click outside closes the panel
        shield.add(self.side_box)
        beside_bar(self.side_box, 10)
        self.side_box.set_margin_start(0)
        self.side_box.set_margin_end(0)
        self.side_revealer = Gtk.Revealer(valign=down)
        self.side_revealer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_LEFT if first else Gtk.RevealerTransitionType.SLIDE_RIGHT)
        self.side_revealer.set_transition_duration(SIDE_SLIDE_MS)
        self.side_revealer.add(shield)
        self.remove(self.revealer)
        both = Gtk.Box(halign=self.revealer.get_halign(), valign=down)
        for w in (self.side_revealer, self.revealer) if first else (self.revealer, self.side_revealer):
            both.pack_start(w, False, False, 0)
        card = self.revealer.get_child().get_child()
        (card.set_margin_start if first else card.set_margin_end)(6)
        self.add(both)
        self.revealer.connect("notify::child-revealed", self.show_side)

    def show_side(self, *_):
        if not self.closing:
            self.side_revealer.set_reveal_child(True)

    def close_panel(self, *_):
        self.side_revealer.set_transition_duration(SLIDE_MS)  # leave together with the folders
        self.side_revealer.set_reveal_child(False)
        return super().close_panel()

    # --- keyboard ---------------------------------------------------------
    def cards(self):
        """The folder card and the picture card."""
        return super().cards()[0], control_lines(self.side_box)

    def focus_start(self):
        """The selected folder."""
        lines = self.cards()[0]
        paths = [folder["path"] for folder in self.data["settings"]["folders"]]
        selected = self.data["settings"]["selected"]
        self.focus(lines[paths.index(selected) if selected in paths else 0][0])
        return False

    def focus_picture(self):
        """The one on the desktop if it is here, else the first."""
        lines = self.cards()[1]
        shown = [b for line in lines for b in line if b.get_style_context().has_class("shown")]
        self.focus(shown[0] if shown else lines[0][0])

    def leave(self, card, dx):
        dx = -dx if BAR == "right" else dx
        if dx > 0 and card == 0:
            self.focus_picture()
        elif dx < 0 and card == 1:
            self.focus_start()

    # --- state ------------------------------------------------------------
    def read(self):
        s = wallpaper.load()
        return {"settings": s, "now": wallpaper.current(),
                "pictures": {f["path"]: wallpaper.pictures(f["path"]) for f in s["folders"]}}

    def structure(self, d):
        return d

    def values(self, d):
        return {}

    # --- layout -----------------------------------------------------------
    def choices(self, options, chosen, action, columns=0):
        grid = Gtk.Grid(column_homogeneous=bool(columns))
        for i, (value, text) in enumerate(options):
            b = button(text, lambda v=value: action(v), *(("small", "chosen") if value == chosen else ("small",)))
            b.set_hexpand(True)
            grid.attach(b, i % (columns or len(options)), i // (columns or len(options)), 1, 1)
        self.list.pack_start(grid, False, False, 0)

    def build(self, d):
        s = d["settings"]
        self.section("Folders")
        for f in s["folders"]:
            count = len(d["pictures"][f["path"]])
            detail = f"{count} picture" + ("" if count == 1 else "s") if os.path.isdir(f["path"]) else "not found"
            if f["theme"]:
                detail = f"\U000f03d8 {pretty(f['theme']).capitalize()}  {detail}"
            chosen = f["path"] == s["selected"]
            self.row("\U000f0770" if chosen else "\U000f024b", f["name"], detail,
                     lambda f=f: self.select(f), active=chosen)
        self.row("\U000f0415", "Add a folder", "", self.pick_folder)

        folder = next((f for f in s["folders"] if f["path"] == s["selected"]), None)
        if folder:
            line = Gtk.Box(homogeneous=True)
            for text, action in (("Rename", self.rename), ("Link theme", self.link_theme), ("Remove", self.take_off)):
                line.pack_start(button(text, lambda a=action: a(folder), "small"), True, True, 0)
            self.list.pack_start(line, False, False, 0)

        # The rest goes in the other card. The helpers add to self.list, so lend them that one.
        self.clear(self.side_box)
        folders, self.list = self.list, self.side_box
        try:
            self.build_side(d, s, folder)
        finally:
            self.list = folders
        self.side_box.show_all()

    def build_side(self, d, s, folder):
        if folder:
            title = label(folder["name"], "title")
            title.set_margin_start(4)
            self.list.pack_start(title, False, False, 4)
            self.list.pack_start(Gtk.Separator(), False, False, 0)
            self.gallery(d["pictures"][folder["path"]], d["now"])
            self.row("\U000f04ad", "Next picture", "Super+W", self.show_next)

        self.section("Change animation")
        self.choices([(n, n) for n in wallpaper.STYLES], s["style"], lambda v: self.put("style", v), columns=6)
        self.section("Animation length")
        self.choices(SPEEDS, s["seconds"], lambda v: self.put("seconds", v))
        self.section("Change by itself every")
        self.choices(TIMES, s["every"], self.set_every)
        self.list.pack_start(key_hints(("Super+Alt+W", "open"), ("←↑↓→", "move"), ("Enter", "choose"),
                                       ("Esc", "close")), False, False, 0)

    def gallery(self, paths, now):
        if not paths:
            self.list.pack_start(label("No pictures in this folder", "dim"), False, False, 4)
            return
        grid = Gtk.Grid(row_spacing=4, column_spacing=4, halign=Gtk.Align.CENTER)
        self.areas = {}
        for i, path in enumerate(paths):
            area = Gtk.DrawingArea()
            area.set_size_request(*THUMB)
            area.connect("draw", self.draw_thumb, path)
            self.areas[path] = area
            b = Gtk.Button()
            b.add(area)
            b.get_style_context().add_class("picture")
            if path == now:
                b.get_style_context().add_class("shown")
            b.set_tooltip_text(pretty(os.path.splitext(os.path.basename(path))[0]))
            b.connect("clicked", lambda _b, p=path: self.show_picture(p))
            grid.attach(b, i % COLUMNS, i // COLUMNS, 1, 1)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(ROWS * (THUMB[1] + 12))
        scroll.add(grid)
        # Rebuilding must not jump back to the top.
        folder, place = os.path.dirname(paths[0]), scroll.get_vadjustment()
        start = self.scrolled.get(folder, 0)
        place.connect("value-changed", lambda a: self.scrolled.__setitem__(folder, a.get_value()))
        if start:
            GLib.timeout_add(30, lambda: (place.set_value(start), False)[1])
        self.list.pack_start(scroll, False, False, 0)
        missing = [p for p in paths if p not in self.thumbs]
        if missing:
            self.thumbs.update(dict.fromkeys(missing))
            threading.Thread(target=self.make_thumbs, args=(missing, self.get_scale_factor() + 1),
                             daemon=True).start()

    def make_thumbs(self, paths, scale):
        """Small copies are kept, because reading the originals takes a while."""
        os.makedirs(THUMBS, exist_ok=True)

        def ready(path):
            pixbuf = self.make_thumb(path, scale)
            if pixbuf:
                GLib.idle_add(self.thumb_ready, path, pixbuf)

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(ready, paths))
        # Then the other folders, so that they open at once. One at a time is enough.
        for others in list(self.data["pictures"].values()):
            for path in others:
                if path not in self.thumbs:
                    self.make_thumb(path, scale, load=False)

    @staticmethod
    def make_thumb(path, scale, load=True):
        """The small picture, or None if it can't be read (its box stays empty)."""
        width, height = THUMB[0] * scale, THUMB[1] * scale
        try:
            key = f"{path} {os.stat(path).st_mtime_ns} {width}x{height}"
            small = os.path.join(THUMBS, hashlib.sha1(key.encode()).hexdigest() + ".png")
            if os.path.exists(small):
                return GdkPixbuf.Pixbuf.new_from_file(small) if load else None
            _format, w, h = GdkPixbuf.Pixbuf.get_file_info(path)
            k = max(width / w, height / h)  # fill the box and cut off the rest
            w, h = max(round(w * k), width), max(round(h * k), height)
            full = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w, h, False)
            pixbuf = full.new_subpixbuf((w - width) // 2, (h - height) // 2, width, height)
            temporary = f"{small}.{os.getpid()}.{threading.get_ident()}"
            pixbuf.savev(temporary, "png", [], [])
            os.replace(temporary, small)
            return pixbuf
        except (OSError, GLib.Error, TypeError, ZeroDivisionError):
            return None

    def thumb_ready(self, path, pixbuf):
        self.thumbs[path] = pixbuf
        if path in self.areas:  # itself, because the scroller caches what it shows
            self.areas[path].queue_draw()
        return False

    def draw_thumb(self, area, cr, path):
        pixbuf = self.thumbs.get(path)
        if pixbuf:
            cr.scale(area.get_allocated_width() / pixbuf.get_width(),
                     area.get_allocated_height() / pixbuf.get_height())
            Gdk.cairo_set_source_pixbuf(cr, pixbuf, 0, 0)
            cr.paint()

    # --- actions ----------------------------------------------------------
    def store(self, settings):
        try:
            wallpaper.save(settings)
            return True
        except OSError as e:
            self.say(f"Could not save: {e}", error=True)
            return False

    def in_background(self, work, *args):
        """Decoding a large picture takes a moment, so keep the panel responsive."""
        if self.busy:
            return
        self.busy = True

        def finished(error):
            self.busy = False
            load_css()  # the camouflage theme changes with the picture
            self.say(error, error=bool(error))
            self.queue_refresh()
            return False

        def job():
            try:
                error = work(*args)
                every = wallpaper.load()["every"]
                if every and not error:
                    error = wallpaper.set_timer(every)  # count again from now
            except Exception as e:  # or the panel would stay busy for good
                error = str(e)
            GLib.idle_add(finished, error)

        threading.Thread(target=job, daemon=True).start()

    def show_picture(self, path):
        self.in_background(wallpaper.show, path)

    def show_next(self):
        self.in_background(wallpaper.show_next)

    def put(self, key, value):
        s = wallpaper.load()
        s[key] = value
        self.store(s)
        self.queue_refresh()

    def set_every(self, minutes):
        self.put("every", minutes)
        error = wallpaper.set_timer(minutes)
        self.say(error, error=bool(error))

    def select(self, folder):
        self.close_form()
        s = wallpaper.load()
        s["selected"] = folder["path"]
        if not self.store(s):
            return
        if themes.current() != "camouflage":  # that one follows the picture instead
            self.use_theme(folder["theme"])
        if os.path.dirname(wallpaper.current()) != folder["path"]:
            self.in_background(wallpaper.show_next)
        self.queue_refresh()

    def use_theme(self, name):
        if not name or name == themes.current():
            return
        theme = themes.find(name)
        if not theme:
            self.say(f"The theme {name} no longer exists", error=True)
            return
        problems = themes.apply(theme)
        load_css()
        if problems:
            self.say("\n".join(problems), error=True)

    def pick_folder(self):
        # This panel holds the keyboard and covers other windows, so step aside.
        self.close_form()
        self.say("")
        dialog = Gtk.FileChooserDialog(title="Choose a wallpaper folder",
                                       action=Gtk.FileChooserAction.SELECT_FOLDER)
        dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Choose", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_current_folder(wallpaper.BASE)

        # GTK would reuse the size of the last file window, which can be taller than the screen.
        dialog.connect("realize", lambda d: d.resize(860, 560))

        def answered(_dialog, response):
            path = dialog.get_filename()
            dialog.destroy()
            self.show()
            if response == Gtk.ResponseType.OK and path:
                self.name_folder(os.path.realpath(path))

        dialog.connect("response", answered)
        self.hide()
        dialog.show_all()

    def name_folder(self, path):
        known = next((f for f in wallpaper.load()["folders"] if os.path.realpath(f["path"]) == path), None)
        if known:
            self.say(f"That folder is already here as {known['name']}", error=True)
        elif not wallpaper.pictures(path):
            self.say(f"No pictures in {os.path.basename(path)}", error=True)
        else:
            def add(name):
                s = wallpaper.load()
                folder = {"name": name, "path": path, "theme": ""}
                s["folders"].append(folder)
                if self.store(s):
                    self.select(folder)

            self.ask_name("Name this folder", pretty(os.path.basename(path)), "Add", add)

    def ask_name(self, title, text, action, done, own=None):
        entry = Gtk.Entry(text=text)

        def submit(*_):
            name = entry.get_text().strip()
            if not name:
                return
            if any(f["name"].lower() == name.lower() and f["path"] != own for f in wallpaper.load()["folders"]):
                self.say(f"There is already a folder called {name}", error=True)
                return
            self.close_form()
            self.say("")
            done(name)

        entry.connect("activate", submit)
        line = Gtk.Box(spacing=4)
        line.pack_start(entry, True, True, 0)
        line.pack_start(button("Cancel", self.close_form), False, False, 0)
        line.pack_start(button(action, submit, "active"), False, False, 0)
        self.say("")
        self.show_form(label(title, "section"), line)
        entry.grab_focus()

    def change_folder(self, path, **changes):
        s = wallpaper.load()
        for f in s["folders"]:
            if f["path"] == path:
                f.update(changes)
        self.store(s)
        self.queue_refresh()

    def rename(self, folder):
        self.ask_name(f"Rename {folder['name']}", folder["name"], "Save",
                      lambda name: self.change_folder(folder["path"], name=name), own=folder["path"])

    def link_theme(self, folder):
        def choose(name):
            self.close_form()
            self.change_folder(folder["path"], theme=name)
            self.use_theme(name)

        grid = Gtk.Grid(column_homogeneous=True)
        for i, name in enumerate(["", *(n for n, _ in themes.themes())]):
            style = ("small", "chosen") if name == folder["theme"] else ("small",)
            grid.attach(button(pretty(name).capitalize() or "None", lambda n=name: choose(n), *style),
                        i % 3, i // 3, 1, 1)
        self.say("")
        self.show_form(label(f"Theme to use with {folder['name']}", "section"), grid)

    def take_off(self, folder):
        def confirmed():
            self.close_form()
            s = wallpaper.load()
            s["folders"] = [f for f in s["folders"] if f["path"] != folder["path"]]
            self.store(s)
            self.queue_refresh()

        if len(wallpaper.load()["folders"]) < 2:
            self.say("This is the only folder. Add another one first.", error=True)
            return
        line = Gtk.Box(spacing=4)
        line.pack_start(label("The pictures stay on disk", "dim", expand=True), True, True, 4)
        line.pack_start(button("Cancel", self.close_form), False, False, 0)
        line.pack_start(button("Remove", confirmed, "danger"), False, False, 0)
        self.say("")
        self.show_form(label(f"Take {folder['name']} off this list?", "section"), line)
