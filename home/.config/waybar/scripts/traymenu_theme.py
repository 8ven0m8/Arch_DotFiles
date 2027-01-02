"""Theme selector for traymenu.py. The work is done by themes.py.

Keyboard: Up/Down move through the themes, Enter applies one and closes the panel.
"""
import subprocess

from gi.repository import Gdk, GLib, Gtk

import themes
from traymenu import LivePanel, key_hints, label, load_css


class ThemePanel(LivePanel):
    title = "\U000f03d8  Theme"
    side = "left"  # opens under the Arch logo
    has_scan = False
    has_switch = False
    footer = "\U000f003b  App launcher"
    settings_cmd = ["wofi", "--show", "drun"]

    def __init__(self):
        super().__init__()
        self.rows = []  # (button, name)
        self.current_row = 0
        self._refresh()

    def read(self):
        return {"themes": themes.themes(), "current": themes.current()}

    def structure(self, d):
        return (d["themes"], d["current"])

    def values(self, d):
        return {}

    def build(self, d):
        self.rows, self.current_row = [], 0
        if not d["themes"]:
            self.section("No themes found in ~/.config/waybar/themes")
        for name, theme in d["themes"]:
            b = Gtk.Button()
            b.get_style_context().add_class("pick")
            box = Gtk.Box(spacing=12)
            sample = Gtk.DrawingArea()
            sample.set_size_request(120, 34)
            sample.connect("draw", self.draw_sample, theme)
            box.pack_start(sample, False, False, 0)
            names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            names.pack_start(label(name.replace("-", " ").title(), expand=True), False, False, 0)
            note = "Adaptive Theme" if name == "camouflage" else theme.get("note")
            if note:
                names.pack_start(label(f"({note})", "note"), False, False, 0)
            box.pack_start(names, True, True, 0)
            if name == d["current"]:
                self.current_row = len(self.rows)
                box.pack_end(label("\U000f012c"), False, False, 0)
                b.get_style_context().add_class("active")
            b.add(box)
            b.connect("clicked", lambda _b, n=name: self.apply(n))
            self.list.pack_start(b, False, False, 2)
            self.rows.append((b, name))
        keys = key_hints(("Super+Alt+T", "open"), ("↑↓", "move"), ("Enter", "apply"), ("Esc", "close"))
        self.list.pack_start(keys, False, False, 0)
        GLib.idle_add(self.select, self.current_row)  # once the rows are on screen

    def select(self, i):
        if self.rows:
            self.rows[i % len(self.rows)][0].grab_focus()
        return False

    def on_key(self, w, event):
        at = next((i for i, (b, _t) in enumerate(self.rows) if b.is_focus()), None)
        if event.keyval in (Gdk.KEY_Down, Gdk.KEY_KP_Down):
            self.select(0 if at is None else at + 1)
            return True
        if event.keyval in (Gdk.KEY_Up, Gdk.KEY_KP_Up):
            self.select(-1 if at is None else at - 1)
            return True
        if event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and at is not None:
            if not self.closing and self.apply(self.rows[at][1]):
                self.close_panel()  # it stays open if there is a problem to read
            return True
        return super().on_key(w, event)

    @staticmethod
    def draw_sample(area, cr, theme):
        """A tiny bar: the theme's background and border, with its main colours inside."""
        def use(name):
            rgba = Gdk.RGBA()
            rgba.parse(theme.get(name, "#888888"))
            Gdk.cairo_set_source_rgba(cr, rgba)

        w, h = area.get_allocated_width(), area.get_allocated_height()
        use("background")
        cr.rectangle(0, 0, w, h)
        cr.fill()
        use("frame")
        cr.set_line_width(4)
        cr.rectangle(0, 0, w, h)
        cr.stroke()
        shown = ("text", "focused", "focused2", "color1", "urgent")
        step = (w - 24) / len(shown)
        for i, name in enumerate(shown):
            use(name)
            cr.rectangle(14 + i * step, h / 2 - 6, step - 6, 12)
            cr.fill()

    def apply(self, name):
        try:
            problems = themes.apply(themes.find(name))
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            problems = [str(e)]
        load_css()
        self.say("\n".join(problems), error=bool(problems))
        self.queue_refresh()
        return not problems
