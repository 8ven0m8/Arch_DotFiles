#!/usr/bin/python3
"""Waybar dropdown panels.  Usage: traymenu.py wifi|bluetooth|audio|battery|clock|system|theme|webcam|awake|wallpaper|display|keys|capture|tailscale|notifications

Running it again with the same argument closes the panel. Esc or a click
outside also closes it. Only one panel is open at a time, and that includes
the swaync notification panel. Colours come from the @define-color lines in style.css.
"""
import ctypes
import os
import re
import signal
import subprocess
import sys
import time

# Waybar kills whatever it started when it reloads, which every theme change makes it do.
# Move out of its reach first, or a panel dies halfway through its work.
if __name__ == "__main__" and os.getsid(0) != os.getpid():
    if os.fork():
        os._exit(0)
    os.setsid()

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, Gio, GLib, Gtk, GtkLayerShell, Pango  # noqa: E402

import barside  # noqa: E402

STYLE = os.path.expanduser("~/.config/waybar/style.css")
PIDFILE = os.path.join(
    os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "waybar-traymenu"
)

MEDIA_PIDFILE = PIDFILE + "-media"
SLIDE_MS = 180
BAR = barside.side()  # the side of the screen where the bar is

FALLBACK_COLORS = {
    "background": "rgba(44, 42, 36, 0.8)",
    "second-background": "rgba(58, 55, 47, 0.9)",
    "text": "#DDD5C4",
    "borders": "#A0907A",
    "focused": "#D08B57",
    "frame": "#D08B57",
    "focused2": "#BFAA80",
    "color1": "#78997A",
    "urgent": "#B05A5A",
}

CSS = """
* { font-family: "Iosevka Nerd Font"; font-size: 15px; }
window { background-color: transparent; }
#card {
  background-color: @background;
  border: 2px solid @frame;
  color: @text;
  padding: 10px;
}
label { color: @text; }
.title { font-weight: bold; color: @focused2; }
.big { font-size: 30px; font-weight: bold; color: @focused2; }
.month label { font-weight: bold; color: @focused2; }
.month.open { background-color: @second-background; }
button.today:hover { background-color: @focused2; }
button.today label, button.today:hover label { color: @background; }
button.shown label { color: @focused; font-weight: bold; }
.weekday { color: @borders; font-size: 13px; padding: 4px 0; }
.day { padding: 4px 0; }
.outside { color: alpha(@borders, 0.45); }
.saturday { color: @focused; }
.today { background-color: @focused; color: @background; font-weight: bold; }
.dim { color: @borders; font-size: 13px; }
.key { color: @focused2; font-size: 13px; }
label.note, button:hover label.note, button.active label.note { color: #F2EEE3; font-size: 11px; }
.section { color: @borders; font-size: 13px; padding: 6px 4px 2px 4px; }
.error { color: @urgent; font-size: 13px; }
separator { background-color: @borders; min-height: 1px; margin: 8px 0; }
button {
  background: none; background-color: transparent; border: none; box-shadow: none;
  text-shadow: none; border-radius: 0; padding: 6px 8px; color: @text; min-height: 0;
}
button:hover, button:focus { background-color: @second-background; }
button:hover label { color: @color1; }
button.picture { padding: 2px; border: 2px solid transparent; }
button.picture:hover { border-color: @borders; }
button.picture.shown { border-color: @focused; }
.keys button:focus { box-shadow: inset 0 0 0 2px @focused2; }
.keys scale:focus { box-shadow: inset 0 0 0 2px @focused2; }
.keys button.picture:focus { box-shadow: none; border-color: @focused2; background-color: @focused2; }
button.pick:focus { box-shadow: inset 4px 0 0 0 @focused; }
button.active label { color: @color1; }
button.danger label { color: @urgent; }
entry {
  background: none; background-color: @second-background; color: @text;
  caret-color: @text; border: 1px solid @borders; border-radius: 0;
  box-shadow: none; padding: 4px 8px; min-height: 0;
}
entry:focus { border-color: @focused; }
switch {
  background: none; background-color: @second-background;
  border: 1px solid @borders; border-radius: 0; font-size: 1px;
}
switch:checked { background-color: @color1; border-color: @color1; }
switch slider {
  background: none; background-color: @text; border: none; border-radius: 0;
  box-shadow: none; min-width: 20px; min-height: 16px;
}
scale { padding: 6px 4px; }
scale trough {
  background: none; background-color: @second-background; border: none;
  border-radius: 0; min-height: 6px;
}
scale highlight { background: none; background-color: @color1; border: none; border-radius: 0; }
scale slider {
  background: none; background-color: @text; border: none; border-radius: 0;
  box-shadow: none; min-width: 10px; min-height: 16px; margin: -5px 0;
}
.daycard { background-color: alpha(@second-background, 0.55); border: 1px solid alpha(@borders, 0.35); padding: 6px; }
.daycard .weekname { color: @borders; font-size: 13px; }
.daycard .number { font-weight: bold; }
.daycard .event { font-size: 13px; }
.daycard .when { color: @focused2; font-size: 12px; }
.daycard.past { background-color: transparent; }
.daycard.past label { color: alpha(@borders, 0.8); }
.daycard.now { background-color: @second-background; border: 2px solid @focused; padding: 5px; }
.daycard.now .weekname, .daycard.now .number { color: @focused; font-weight: bold; }
image.logo { color: @focused2; }
#behind { background-color: rgba(0, 0, 0, 0.62); }
#space { background-color: @background; border: 2px solid alpha(@borders, 0.25); }
#space #preview, #space #line { opacity: 0.75; }
#space, #space #preview, #space #line, #space #number { transition: all 130ms ease-out; }
#space.chosen { background-color: @second-background; }
#space.chosen #preview, #space.chosen #line { opacity: 1; }
#space #line { padding: 8px 10px; }
#space #number { background-color: @second-background; color: @text; font-weight: bold; padding: 1px 8px; }
#space.chosen #number { background-color: @focused; color: @background; }
.song { font-weight: bold; color: @focused2; font-size: 16px; }
button.source { padding: 0; }
button.source label, button.source:disabled label { color: @borders; font-size: 12px; }
button.source:hover { background-color: transparent; }
button.media { padding: 4px 10px; }
button.media label { font-size: 20px; }
button.media.on label { color: @color1; }
button.media.play { background-color: @text; padding: 4px 16px; }
button.media.play:hover { background-color: @focused2; }
button.media.play label, button.media.play:hover label { color: @background; }
progressbar trough, progressbar progress { border: none; border-radius: 0; min-height: 8px; }
progressbar trough { background: none; background-color: @second-background; }
progressbar progress { background: none; background-color: @color1; }
button.small { padding: 3px 6px; }
button.chosen { background-color: @second-background; }
button.chosen label { color: @color1; font-weight: bold; }
button:disabled label { color: alpha(@borders, 0.6); }
scrollbar, scrollbar trough { background-color: transparent; border: none; }
scrollbar slider { background-color: @borders; border-radius: 0; min-width: 4px; }
"""


css_provider = None


def load_css():
    """Load the colours and styles. Call it again after the theme changes."""
    global css_provider
    colors = dict(FALLBACK_COLORS)
    try:
        with open(STYLE, encoding="utf-8") as f:
            colors.update(re.findall(r"@define-color\s+([\w-]+)\s+([^;]+);", f.read()))
    except OSError:
        pass
    defs = "".join(f"@define-color {k} {v};\n" for k, v in colors.items())
    # The card must stay readable over windows, so drop the bar's transparency.
    rgba = Gdk.RGBA()
    if rgba.parse(colors["background"]):
        rgba.alpha = 1.0
        defs += f"@define-color background {rgba.to_string()};\n"
    screen = Gdk.Screen.get_default()
    if css_provider:
        Gtk.StyleContext.remove_provider_for_screen(screen, css_provider)
    css_provider = provider = Gtk.CssProvider()
    skin = os.path.dirname(STYLE) + "/skin"  # a theme can bring its own styles (themes.py)
    try:
        with open(skin + "/tray.css", encoding="utf-8") as f:
            extra = f.read().replace("SKIN/", os.path.realpath(skin) + "/")
    except OSError:
        extra = ""
    try:
        provider.load_from_data((defs + CSS + extra).encode())
    except GLib.Error:  # a mistake in the skin must not take the trays away
        provider.load_from_data((defs + CSS).encode())
    Gtk.StyleContext.add_provider_for_screen(
        screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1
    )


def label(text, *classes, expand=False):
    w = Gtk.Label(label=text, xalign=0)
    w.set_ellipsize(Pango.EllipsizeMode.END)
    w.set_hexpand(expand)
    for c in classes:
        w.get_style_context().add_class(c)
    return w


def button(text, callback, *classes):
    b = Gtk.Button()
    b.add(Gtk.Label(label=text))
    for c in classes:
        b.get_style_context().add_class(c)
    b.connect("clicked", lambda *_: callback())
    return b


def key_hints(*pairs):
    """A line of shortcuts: (key, what it does) pairs."""
    keys = Gtk.Box(spacing=14, halign=Gtk.Align.CENTER, margin_top=8)
    for key, what in pairs:
        hint = Gtk.Box(spacing=5)
        for text, style in ((key, "key"), (what, "dim")):
            w = Gtk.Label(label=text)
            w.get_style_context().add_class(style)
            hint.pack_start(w, False, False, 0)
        keys.pack_start(hint, False, False, 0)
    return keys


def beside_bar(card, ends):
    """Leave 4px to the bar, and some room at the screen's edges."""
    for name in ("top", "bottom", "start", "end"):
        near = name == {"left": "start", "right": "end"}.get(BAR, BAR)
        along = (name in ("start", "end")) == (BAR in ("top", "bottom"))
        getattr(card, "set_margin_" + name)(4 if near else ends if along else 0)


class Panel(Gtk.Window):
    title = ""
    settings_cmd = []
    footer = "󰒓  Advanced settings"
    side = "right"
    has_scan = True
    has_switch = True
    max_height = 420

    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.pending = 0
        self.confirm_forget = None
        self.setting_switch = False

        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "waybar-traymenu")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        for edge in ("TOP", "BOTTOM", "LEFT", "RIGHT"):
            GtkLayerShell.set_anchor(self, getattr(GtkLayerShell.Edge, edge), True)
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.EXCLUSIVE)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, name="card")
        card.set_size_request(340, -1)
        shield = Gtk.EventBox(halign=Gtk.Align.END, valign=Gtk.Align.START)
        shield.connect("button-press-event", lambda *_: True)
        shield.add(card)
        # The window starts at the bar's inner edge, so the card slides out from under it.
        edge = {"left": Gtk.Align.START, "center": Gtk.Align.CENTER}.get(self.side, Gtk.Align.END)
        beside_bar(card, 10)
        across, down, slide = {
            "top": (edge, Gtk.Align.START, "SLIDE_DOWN"), "bottom": (edge, Gtk.Align.END, "SLIDE_UP"),
            "left": (Gtk.Align.START, edge, "SLIDE_RIGHT"), "right": (Gtk.Align.END, edge, "SLIDE_LEFT")}[BAR]
        self.closing = False
        self.side_revealer = None  # set by panels with a second card beside this one
        self.revealer = Gtk.Revealer(halign=across, valign=down)
        self.revealer.set_transition_type(getattr(Gtk.RevealerTransitionType, slide))
        self.revealer.set_transition_duration(SLIDE_MS)
        self.revealer.add(shield)
        self.add(self.revealer)
        self.connect("map", lambda *_: self.revealer.set_reveal_child(True))
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", lambda *_: self.close_panel())
        self.connect("key-press-event", self.on_key)

        head = Gtk.Box(spacing=8)
        head.pack_start(label(self.title, "title", expand=True), True, True, 4)
        if self.has_scan:
            head.pack_start(button("󰑐", self.scan), False, False, 0)
        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.switch.connect("notify::active", self.on_switch)
        if self.has_switch:
            head.pack_start(self.switch, False, False, 0)
        card.pack_start(head, False, False, 0)
        card.pack_start(Gtk.Separator(), False, False, 0)

        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(self.max_height)
        self.list.set_margin_end(10)  # keep the overlay scrollbar off the text
        scroll.add(self.list)
        self.scroll = scroll
        card.pack_start(scroll, False, False, 0)

        self.form = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.pack_start(self.form, False, False, 0)
        self.status = label("", "dim")
        self.status.set_line_wrap(True)
        self.status.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.status.set_max_width_chars(38)
        self.status.set_no_show_all(True)
        card.pack_start(self.status, False, False, 4)
        if self.footer:
            card.pack_start(Gtk.Separator(), False, False, 0)
            card.pack_start(button(self.footer, self.open_settings), False, False, 0)

    # --- shared behaviour -------------------------------------------------
    def on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            if self.form.get_children():
                self.close_form()
            else:
                self.close_panel()
            return True
        return False

    def close_panel(self, *_):
        if not self.closing:
            self.closing = True
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
            # The reverse of opening: a card beside this one goes back in first.
            if self.side_revealer and self.side_revealer.get_reveal_child():
                self.side_revealer.set_reveal_child(False)
                GLib.timeout_add(self.side_revealer.get_transition_duration() + 20, self.slide_away)
            else:
                self.slide_away()
        return True

    def slide_away(self):
        self.revealer.set_reveal_child(False)
        # Exit directly: Gtk.main_quit() can deadlock here in its final Wayland sync.
        GLib.timeout_add(SLIDE_MS + 40, lambda: os._exit(0))
        return False

    def open_settings(self):
        try:
            subprocess.Popen(self.settings_cmd, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            self.say(str(e), error=True)
            return
        self.close_panel()

    def say(self, text, error=False):
        ctx = self.status.get_style_context()
        ctx.remove_class("dim" if error else "error")
        ctx.add_class("error" if error else "dim")
        self.status.set_text(text)
        self.status.set_visible(bool(text))

    def show_form(self, *widgets):
        self.clear(self.form)
        for w in widgets:
            self.form.pack_start(w, False, False, 0)
        self.form.show_all()

    def close_form(self):
        self.clear(self.form)

    @staticmethod
    def clear(box):
        for c in box.get_children():
            c.destroy()

    def set_switch(self, on):
        self.setting_switch = True
        self.switch.set_active(on)
        self.setting_switch = False

    def on_switch(self, sw, _p):
        if not self.setting_switch:
            self.close_form()
            self.set_power(sw.get_active())

    def queue_refresh(self, *_):
        if not self.pending:
            self.pending = GLib.timeout_add(150, self._refresh)

    def _refresh(self):
        self.pending = 0
        adj = self.scroll.get_vadjustment()
        position = adj.get_value()
        self.clear(self.list)
        self.refresh()
        self.list.show_all()
        if position:  # restore once the new rows have been laid out
            GLib.timeout_add(30, lambda: (adj.set_value(position), False)[1])
        return False

    def section(self, text):
        self.list.pack_start(label(text, "section"), False, False, 0)

    def row(self, icon, name, detail, on_click, active=False, forget=None, key=None):
        box = Gtk.Box()
        b = Gtk.Button()
        inner = Gtk.Box(spacing=10)
        inner.pack_start(label(icon), False, False, 0)
        inner.pack_start(label(name, expand=True), True, True, 0)
        if detail:
            inner.pack_end(label(detail, "dim"), False, False, 0)
        b.add(inner)
        if active:
            b.get_style_context().add_class("active")
        b.connect("clicked", lambda *_: on_click())
        box.pack_start(b, True, True, 0)
        if forget:
            if self.confirm_forget == key:
                box.pack_end(button("Forget?", lambda: self.do_forget(forget), "danger"),
                             False, False, 0)
            else:
                box.pack_end(button("󰆴", lambda: self.ask_forget(key)), False, False, 0)
        self.list.pack_start(box, False, False, 0)

    def ask_forget(self, key):
        self.confirm_forget = key
        self.queue_refresh()

    def do_forget(self, action):
        self.confirm_forget = None
        action()
        self.queue_refresh()


class LivePanel(Panel):
    """A panel with sliders: rows are rebuilt only when the structure changes,
    so a refresh never interrupts a drag."""
    max_height = 640

    def __init__(self):
        super().__init__()
        self.data = None
        self.shape = object()  # equals nothing, so the first refresh builds
        self.sliders = {}
        self.dragging = None
        self.moved = {}  # slider: when it was last moved by hand
        self.updating = False

    def _refresh(self):
        self.pending = 0
        if self.dragging is not None:
            return False  # refreshed again on release
        self.data = self.read()
        shape = self.structure(self.data)
        if shape != self.shape:
            self.shape = shape
            adj = self.scroll.get_vadjustment()
            position = adj.get_value()
            self.clear(self.list)
            self.sliders = {}
            self.build(self.data)
            self.list.show_all()
            if position:
                GLib.timeout_add(30, lambda: (adj.set_value(position), False)[1])
        self.update(self.data)
        return False

    def update(self, data):
        self.updating = True
        for key, value in self.values(data).items():
            # What was just moved may not have been carried out yet, so it isn't put back.
            if key in self.sliders and key != self.dragging and time.time() - self.moved.get(key, 0) > 1:
                self.sliders[key].set_value(value)
        self.updating = False

    def as_root(self, script, args, done):
        """Run a shell script as root, then call done(exit code, error text)."""
        def finished(proc, res):
            _ok, _out, err = proc.communicate_utf8_finish(res)
            self.show()
            done(proc.get_exit_status() if proc.get_if_exited() else -1, (err or "").strip())

        # This panel holds the keyboard, so step aside for the password prompt.
        self.hide()
        try:
            proc = Gio.Subprocess.new(["pkexec", "/bin/sh", "-c", script, "sh", *args],
                                      Gio.SubprocessFlags.STDERR_PIPE)
        except GLib.Error as e:
            self.show()
            done(-1, e.message)
            return
        proc.communicate_utf8_async(None, None, finished)

    @staticmethod
    def left(widget):
        widget.set_halign(Gtk.Align.START)
        return widget

    def slider(self, key, icon, low, high, on_change, on_icon=None, unit="%"):
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
        scale.set_draw_value(False)
        scale.set_increments(1, 5)
        number = Gtk.Label(xalign=1, width_chars=5)
        waiting = []

        def send():
            waiting.clear()
            on_change(round(scale.get_value()))
            return False

        def changed(_):
            number.set_text(f"{round(scale.get_value())}{unit}")
            if not self.updating:
                self.moved[key] = time.time()
            if not self.updating and not waiting:
                waiting.append(GLib.timeout_add(40, send))  # don't flood while dragging

        def pressed(*_):
            self.dragging = key

        def released(*_):
            self.dragging = None
            self.queue_refresh()

        def wheel(w, _event):
            w.stop_emission_by_name("scroll-event")  # the wheel scrolls the panel instead
            return False

        scale.connect("value-changed", changed)
        scale.connect("button-press-event", pressed)
        scale.connect("button-release-event", released)
        scale.connect("scroll-event", wheel)
        box = Gtk.Box()
        if on_icon:
            box.pack_start(button(icon, on_icon), False, False, 0)
        else:
            w = label(icon)
            w.set_ellipsize(Pango.EllipsizeMode.NONE)
            w.set_margin_start(8)
            w.set_margin_end(8)
            box.pack_start(w, False, False, 0)
        box.pack_start(scale, True, True, 0)
        box.pack_start(number, False, False, 4)
        self.list.pack_start(box, False, False, 0)
        self.sliders[key] = scale
        changed(scale) if self.updating else number.set_text(f"{low}{unit}")
        return scale


ARROWS = {Gdk.KEY_Up: (0, -1), Gdk.KEY_Down: (0, 1), Gdk.KEY_Left: (-1, 0), Gdk.KEY_Right: (1, 0),
          Gdk.KEY_KP_Up: (0, -1), Gdk.KEY_KP_Down: (0, 1), Gdk.KEY_KP_Left: (-1, 0),
          Gdk.KEY_KP_Right: (1, 0)}


def control_lines(widget):
    """The buttons and sliders in a widget as lines, each from left to right."""
    if isinstance(widget, (Gtk.Button, Gtk.Scale)):
        return [[widget]]
    if isinstance(widget, Gtk.Grid):
        lines = {}
        for child in widget.get_children():
            left, top = (widget.child_get_property(child, k) for k in ("left-attach", "top-attach"))
            lines.setdefault(top, []).append((left, child))
        return [[child for _left, child in sorted(lines[top], key=lambda c: c[0])] for top in sorted(lines)]
    if not isinstance(widget, Gtk.Container):
        return []
    inside = [line for child in widget.get_children() for line in control_lines(child)]
    if isinstance(widget, Gtk.Box) and widget.get_orientation() == Gtk.Orientation.HORIZONTAL and inside:
        return [[b for line in inside for b in line]]
    return inside


class KeyPanel(LivePanel):
    """A panel for the arrow keys: they move between the controls and move sliders. Enter chooses."""

    def __init__(self):
        super().__init__()
        self.column = None  # where Up and Down are heading, across lines of other lengths
        self.revealer.get_child().get_child().get_style_context().add_class("keys")

    def cards(self):
        """The lines of controls, for each card of the panel."""
        return (control_lines(self.list) + control_lines(self.form),)

    def position(self):
        """(card, line, place in the line) of the focused control, or None."""
        return next(((c, y, x) for c, lines in enumerate(self.cards()) for y, line in enumerate(lines)
                     for x, b in enumerate(line) if b.is_focus()), None)

    def focus(self, b):
        b.grab_focus()
        scroll = b.get_ancestor(Gtk.ScrolledWindow)
        if scroll:  # bring it into view
            place = scroll.get_vadjustment()
            _x, y = b.translate_coordinates(scroll, 0, 0) or (0, 0)
            below = y + b.get_allocated_height() - scroll.get_allocated_height()
            place.set_value(place.get_value() + (y if y < 0 else max(below, 0)))
        return False

    def focus_start(self):
        """Where the keyboard begins: what is chosen in the first line, else its first control."""
        lines = self.cards()[0]
        if lines:
            chosen = [b for b in lines[0] if b.get_style_context().has_class("chosen")]
            self.focus((chosen or lines[0])[0])
        return False

    def leave(self, card, dx):
        """Left or Right was pressed at the end of a line."""

    def on_key(self, w, event):
        if event.keyval not in ARROWS or isinstance(self.get_focus(), Gtk.Entry):
            return super().on_key(w, event)
        at = self.position()
        if not at:
            self.focus_start()
            return True
        (dx, dy), (card, y, x) = ARROWS[event.keyval], at
        lines = self.cards()[card]
        if dy:
            if 0 <= y + dy < len(lines):
                # Lines differ in length, so go to the control nearest to straight up or down.
                def middle(b):
                    left, _y = b.translate_coordinates(self, 0, 0) or (0, 0)
                    return left + b.get_allocated_width() / 2
                if self.column is None:
                    self.column = middle(lines[y][x])
                self.focus(min(lines[y + dy], key=lambda b: abs(middle(b) - self.column)))
            return True
        if isinstance(lines[y][x], Gtk.Scale):
            lines[y][x].set_value(lines[y][x].get_value() + 5 * dx)
            return True
        self.column = None
        if 0 <= x + dx < len(lines[y]):
            self.focus(lines[y][x + dx])
        else:
            self.leave(card, dx)
        return True

    def _refresh(self):
        """Rebuilding replaces the controls, so put the focus back in the same place."""
        at, shape = self.position() if self.data else None, self.shape
        super()._refresh()
        if at and self.shape is not shape and not self.position():  # not if it is in the form
            self.focus_at(at)
        return False

    def focus_at(self, at):
        card, y, x = at
        lines = self.cards()[card]
        if lines:
            line = lines[min(y, len(lines) - 1)]
            line[min(x, len(line) - 1)].grab_focus()

    def show_form(self, *widgets):
        super().show_form(*widgets)
        buttons = [b for line in control_lines(self.form) for b in line]
        chosen = [b for b in buttons if b.get_style_context().has_class("chosen")]
        if buttons:
            (chosen or buttons)[0].grab_focus()

    def close_form(self):
        had_form = bool(self.form.get_children())
        super().close_form()
        if had_form:
            self.focus_start()


class WifiPanel(Panel):
    title = "󰤨  Wi-Fi"
    settings_cmd = ["nm-connection-editor"]
    ICONS = "󰤯󰤟󰤢󰤥󰤨"

    def __init__(self):
        gi.require_version("NM", "1.0")
        from gi.repository import NM
        self.NM = NM
        super().__init__()
        self.client = NM.Client.new(None)
        self.dev = next((d for d in self.client.get_devices()
                         if isinstance(d, NM.DeviceWifi)), None)
        self.client.connect("notify::wireless-enabled", self.queue_refresh)
        self.client.connect("connection-added", self.queue_refresh)
        self.client.connect("connection-removed", self.queue_refresh)
        if self.dev:
            for sig in ("access-point-added", "access-point-removed",
                        "notify::active-access-point", "state-changed"):
                self.dev.connect(sig, self.queue_refresh)
        self._refresh()
        self.scan()
        GLib.timeout_add_seconds(5, lambda: (self.queue_refresh(), True)[1])

    def set_power(self, on):
        NM = self.NM

        def done(client, res):
            try:
                client.dbus_set_property_finish(res)
            except GLib.Error as e:
                self.say(e.message, error=True)
            self.queue_refresh()

        self.client.dbus_set_property(
            NM.DBUS_PATH, NM.DBUS_INTERFACE, "WirelessEnabled",
            GLib.Variant("b", on), -1, None, done)
        if on:
            GLib.timeout_add_seconds(2, lambda: (self.scan(), False)[1])

    def scan(self):
        if not self.dev or not self.client.wireless_get_enabled():
            return

        def done(dev, res):
            try:
                dev.request_scan_finish(res)
            except GLib.Error:
                pass  # NetworkManager rate-limits scans; the cached list is still valid
            self.queue_refresh()

        self.dev.request_scan_async(None, done)

    def networks(self):
        """Strongest access point per SSID, keyed by raw SSID bytes."""
        best = {}
        for ap in self.dev.get_access_points():
            ssid = ap.get_ssid()
            if not ssid or not ssid.get_data().strip(b"\0"):
                continue
            raw = ssid.get_data()
            if raw not in best or ap.get_strength() > best[raw].get_strength():
                best[raw] = ap
        return best

    def security(self, ap):
        F = getattr(self.NM, "80211ApSecurityFlags")
        flags = int(ap.get_wpa_flags()) | int(ap.get_rsn_flags())
        if flags & int(F.KEY_MGMT_802_1X):
            return "enterprise"
        if flags & int(F.KEY_MGMT_PSK):
            return "wpa-psk"
        if flags & int(F.KEY_MGMT_SAE):
            return "sae"
        if flags & int(F.KEY_MGMT_OWE):
            return "owe"
        if int(ap.get_flags()) & int(getattr(self.NM, "80211ApFlags").PRIVACY):
            return "wep"
        return "open"

    def refresh(self):
        if not self.dev:
            self.say("No Wi-Fi adapter found", error=True)
            return
        on = self.client.wireless_get_enabled()
        self.set_switch(on)
        if not on:
            self.section("Wi-Fi is off")
            return
        nets = self.networks()
        current = self.dev.get_active_access_point()
        cur = current.get_ssid().get_data() if current and current.get_ssid() else None
        connections = self.client.get_connections()
        saved, other = [], []
        for raw, ap in sorted(nets.items(), key=lambda kv: -kv[1].get_strength()):
            # Not ap.filter_connections(): it crashes when called from Python.
            profiles = [c for c in connections if ap.connection_valid(c)]
            if raw != cur:
                (saved if profiles else other).append((raw, ap, profiles))

        if cur is not None:
            name = self.NM.utils_ssid_to_utf8(cur)
            ready = self.dev.get_state() == self.NM.DeviceState.ACTIVATED
            ip = self.dev.get_ip4_config()
            addrs = ip.get_addresses() if ip else []
            self.section("Connected" if ready else "Connecting…")
            self.row(self.icon(current), name, "Disconnect", self.disconnect_wifi, active=True)
            if ready and addrs:
                self.list.pack_start(
                    label(f"    {addrs[0].get_address()}  ·  {current.get_strength()}%", "dim"),
                    False, False, 0)
        for heading, group in (("Saved", saved), ("Available", other)):
            if group:
                self.section(heading)
            for raw, ap, profiles in group:
                sec = self.security(ap)
                self.row(self.icon(ap), self.NM.utils_ssid_to_utf8(raw),
                         "open" if sec in ("open", "owe") else "󰌾",
                         lambda a=ap, p=profiles: self.pick(a, p),
                         forget=(lambda p=profiles: self.forget(p)) if profiles else None,
                         key=raw)
        if not nets:
            self.section("Scanning…")

    def icon(self, ap):
        return self.ICONS[min(ap.get_strength() // 20, 4)]

    def pick(self, ap, profiles):
        self.close_form()
        sec = self.security(ap)
        if profiles:
            self.activate_saved(ap, profiles[0])
        elif sec in ("enterprise", "wep"):
            self.say("This network needs extra details. Use Advanced settings.", error=True)
        elif sec in ("open", "owe"):
            self.connect_new(ap, sec, None)
        else:
            self.ask_password(ap, sec)

    def ask_password(self, ap, sec):
        name = self.NM.utils_ssid_to_utf8(ap.get_ssid().get_data())
        entry = Gtk.Entry(visibility=False, placeholder_text="Password")
        entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)

        def submit():
            pw = entry.get_text()
            if sec == "wpa-psk" and not self.NM.utils_wpa_psk_valid(pw):
                self.say("Password must be at least 8 characters", error=True)
                return
            if pw:
                self.close_form()
                self.connect_new(ap, sec, pw)

        entry.connect("activate", lambda *_: submit())
        line = Gtk.Box(spacing=4)
        line.pack_start(entry, True, True, 0)
        line.pack_start(
            button("󰈈", lambda: entry.set_visibility(not entry.get_visibility())),
            False, False, 0)
        line.pack_start(button("Join", submit, "active"), False, False, 0)
        self.say("")
        self.show_form(label(f"Join {name}", "section"), line)
        entry.grab_focus()

    def activate_saved(self, ap, profile):
        def done(client, res):
            try:
                self.watch(client.activate_connection_finish(res), None, ap)
            except GLib.Error as e:
                self.say(e.message, error=True)

        self.say("Connecting…")
        self.client.activate_connection_async(profile, self.dev, ap.get_path(), None, done)

    def build_profile(self, ap, sec, password):
        NM = self.NM
        conn = NM.SimpleConnection.new()
        wifi = NM.SettingWireless.new()
        wifi.props.ssid = ap.get_ssid()
        conn.add_setting(wifi)
        if sec != "open":
            s = NM.SettingWirelessSecurity.new()
            s.props.key_mgmt = sec
            if password:
                s.props.psk = password
            conn.add_setting(s)
        return conn

    def connect_new(self, ap, sec, password):
        def done(client, res):
            try:
                active = client.add_and_activate_connection_finish(res)
            except GLib.Error as e:
                self.say(e.message, error=True)
                return
            self.watch(active, active.get_connection(), ap)

        self.say("Connecting…")
        self.client.add_and_activate_connection_async(
            self.build_profile(ap, sec, password), self.dev, ap.get_path(), None, done)

    def watch(self, active, new_profile, ap):
        """Report the outcome; drop a just-created profile if it never worked."""
        State = self.NM.ActiveConnectionState
        finished = []

        def check(*_):
            state = active.get_state()
            if finished:
                return
            if state == State.ACTIVATED:
                finished.append(1)
                self.say("")
            elif state == State.DEACTIVATED:
                finished.append(1)
                if new_profile:
                    new_profile.delete_async(None, None)
                    self.say("Could not connect. Check the password and try again.", error=True)
                else:
                    self.say("Could not connect. If the password changed, forget the "
                             "network and join again.", error=True)
            self.queue_refresh()

        active.connect("notify::state", check)
        check()

    def disconnect_wifi(self):
        def done(dev, res):
            try:
                dev.disconnect_finish(res)
            except GLib.Error as e:
                self.say(e.message, error=True)
            self.queue_refresh()

        self.dev.disconnect_async(None, done)

    def forget(self, profiles):
        def done(conn, res):
            try:
                conn.delete_finish(res)
            except GLib.Error as e:
                self.say(e.message, error=True)
            self.queue_refresh()

        for p in profiles:
            p.delete_async(None, done)


AGENT_XML = """<node><interface name="org.bluez.Agent1">
<method name="Release"/>
<method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
<method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
<method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/>
<arg type="q" direction="in"/></method>
<method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
<method name="RequestAuthorization"><arg type="o" direction="in"/></method>
<method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="Cancel"/>
</interface></node>"""


class BluetoothPanel(Panel):
    title = "󰂯  Bluetooth"
    settings_cmd = ["blueman-manager"]
    AGENT = "/org/waybar/traymenu/agent"
    ICONS = {"audio": "󰋋", "phone": "󰏲", "computer": "󰌢", "input-mouse": "󰍽",
             "input-keyboard": "󰌌", "input-gaming": "󰊗"}

    def __init__(self):
        super().__init__()
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        self.adapter = None
        self.busy = {}
        self.pairing = None
        self.discovering = False
        node = Gio.DBusNodeInfo.new_for_xml(AGENT_XML)
        self.bus.register_object(self.AGENT, node.interfaces[0], self.on_agent, None, None)
        self.call("/org/bluez", "org.bluez.AgentManager1", "RegisterAgent",
                  GLib.Variant("(os)", (self.AGENT, "DisplayYesNo")))
        self.bus.signal_subscribe("org.bluez", None, None, None, None,
                                  Gio.DBusSignalFlags.NONE, self.queue_refresh)
        self._refresh()
        self.scan()

    def call(self, path, iface, method, args=None, done=None, timeout=60000):
        def finish(bus, res):
            error = None
            try:
                bus.call_finish(res)
            except GLib.Error as e:
                error = Gio.DBusError.get_remote_error(e) or e.message
            if done:
                done(error)

        self.bus.call("org.bluez", path, iface, method, args, None,
                      Gio.DBusCallFlags.NONE, timeout, None, finish)

    def set_prop(self, path, iface, name, value, done=None):
        self.call(path, "org.freedesktop.DBus.Properties", "Set",
                  GLib.Variant("(ssv)", (iface, name, value)), done)

    def objects(self):
        try:
            return self.bus.call_sync(
                "org.bluez", "/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects",
                None, None, Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]
        except GLib.Error:
            return {}

    def set_power(self, on):
        # rfkill as well as BlueZ, because the bar icon reads the rfkill state.
        subprocess.run(["rfkill", "unblock" if on else "block", "bluetooth"], check=False)
        if on:
            def power():
                def done(err):
                    if err:
                        self.say("Could not turn Bluetooth on", error=True)
                    else:
                        self.scan()
                    self.queue_refresh()
                if self.adapter:
                    self.set_prop(self.adapter, "org.bluez.Adapter1", "Powered",
                                  GLib.Variant("b", True), done)
                return False
            GLib.timeout_add(500, power)
        self.discovering = False
        self.queue_refresh()

    def scan(self):
        if self.adapter and self.powered and not self.discovering:
            self.discovering = True

            def done(err):
                if err:
                    self.discovering = False
            self.call(self.adapter, "org.bluez.Adapter1", "StartDiscovery", done=done)
            GLib.timeout_add_seconds(30, self.stop_scan)

    def stop_scan(self):
        if self.discovering and self.adapter:
            self.discovering = False
            self.call(self.adapter, "org.bluez.Adapter1", "StopDiscovery")
        return False

    def refresh(self):
        objs = self.objects()
        self.adapter = next((p for p, i in objs.items() if "org.bluez.Adapter1" in i), None)
        if not self.adapter:
            self.powered = False
            self.set_switch(False)
            self.section("No Bluetooth adapter found")
            return
        props = objs[self.adapter]["org.bluez.Adapter1"]
        self.powered = props.get("Powered", False)
        self.set_switch(self.powered)
        if not self.powered:
            self.section("Bluetooth is off")
            return
        mine, other = [], []
        for path, ifaces in objs.items():
            d = ifaces.get("org.bluez.Device1")
            if not d or not path.startswith(self.adapter + "/"):
                continue
            battery = ifaces.get("org.bluez.Battery1", {}).get("Percentage")
            if d.get("Paired"):
                mine.append((path, d, battery))
            elif "Name" in d and ("RSSI" in d or path in self.busy):
                other.append((path, d, battery))  # nameless beacons are just noise
        mine.sort(key=lambda x: (not x[1].get("Connected"), x[1].get("Alias", "")))
        other.sort(key=lambda x: -x[1].get("RSSI", -999))
        for heading, group in (("My devices", mine), ("Nearby", other)):
            if group:
                self.section(heading)
            for path, d, battery in group:
                connected = d.get("Connected", False)
                detail = self.busy.get(path)
                if not detail and connected:
                    detail = f"󰁹 {battery}%" if battery is not None else "connected"
                self.row(self.icon(d), d.get("Alias", d["Address"]), detail,
                         lambda p=path, x=d: self.pick(p, x),
                         active=connected and d.get("Paired", False),
                         forget=(lambda p=path: self.forget(p)) if d.get("Paired") else None,
                         key=path)
        if props.get("Discovering"):
            self.section("Searching for devices…")
        elif not mine and not other:
            self.section("No devices found")

    def icon(self, d):
        kind = d.get("Icon", "")
        return next((g for k, g in self.ICONS.items() if kind.startswith(k)), "󰂯")

    def pick(self, path, d):
        if path in self.busy:
            return
        self.say("")
        name = d.get("Alias", d["Address"])
        if d.get("Paired"):
            method = "Disconnect" if d.get("Connected") else "Connect"
            self.busy[path] = method.rstrip("e") + "ing…"
            self.call(path, "org.bluez.Device1", method, done=lambda e: self.finish(path, name, e))
        else:
            self.busy[path] = "Pairing…"
            self.pairing = path

            def paired(err):
                self.pairing = None
                self.close_form()
                if err:
                    self.finish(path, name, err)
                    return
                self.set_prop(path, "org.bluez.Device1", "Trusted", GLib.Variant("b", True))
                self.busy[path] = "Connecting…"
                self.queue_refresh()
                self.call(path, "org.bluez.Device1", "Connect",
                          done=lambda e: self.finish(path, name, e))

            self.call(path, "org.bluez.Device1", "Pair", done=paired)
        self.queue_refresh()

    def finish(self, path, name, err):
        self.busy.pop(path, None)
        if err:
            self.say(f"{name}: could not connect. Is it on and in range?", error=True)
        self.queue_refresh()

    def forget(self, path):
        self.call(self.adapter, "org.bluez.Adapter1", "RemoveDevice",
                  GLib.Variant("(o)", (path,)), lambda e: self.queue_refresh())

    def on_agent(self, _bus, _sender, _path, _iface, method, params, invocation):
        """Pairing prompts. Only answers for the device the user just clicked."""
        args = params.unpack()

        def reject():
            invocation.return_dbus_error("org.bluez.Error.Rejected", "Rejected")

        if method in ("Release", "Cancel"):
            self.close_form()
            invocation.return_value(None)
        elif not args or args[0] != self.pairing:
            reject()
        elif method == "RequestConfirmation":
            def answer(ok):
                self.close_form()
                invocation.return_value(None) if ok else reject()
            line = Gtk.Box(spacing=4)
            line.pack_start(label(f"{args[1]:06d}", "title", expand=True), True, True, 4)
            line.pack_start(button("No", lambda: answer(False), "danger"), False, False, 0)
            line.pack_start(button("Yes", lambda: answer(True), "active"), False, False, 0)
            self.show_form(label("Does this code match the device?", "section"), line)
        elif method in ("DisplayPasskey", "DisplayPinCode"):
            code = f"{args[1]:06d}" if method == "DisplayPasskey" else args[1]
            self.show_form(label("Type this code on the device:", "section"), label(code, "title"))
            invocation.return_value(None)
        elif method in ("RequestAuthorization", "AuthorizeService"):
            invocation.return_value(None)
        else:
            reject()


def replace_running(mode):
    """Close any open panel. Returns True if it was the same one (toggle off)."""
    try:
        with open(PIDFILE) as f:
            pid, old_mode = f.read().split()
        with open(f"/proc/{int(pid)}/cmdline", "rb") as f:
            if b"traymenu.py" not in f.read():
                return False
        os.kill(int(pid), signal.SIGTERM)
        if old_mode != mode:
            # Let it finish sliding away, so two panels are never on screen together.
            for _ in range(100):
                time.sleep(0.01)
                with open(f"/proc/{int(pid)}/cmdline", "rb") as f:
                    if not f.read():  # exited, waiting to be reaped
                        break
        return old_mode == mode
    except (OSError, ValueError):
        return False


def die_with_parent():
    """For helper processes: exit together with the panel (PR_SET_PDEATHSIG)."""
    ctypes.CDLL(None).prctl(1, signal.SIGTERM)


def swaync(action):
    try:
        subprocess.run(["swaync-client", action, "--skip-wait"], timeout=2,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass


def running(pidfile):
    """The process id in pidfile, if it is still one of ours."""
    try:
        with open(pidfile) as f:
            pid = int(f.read().split()[0])
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return pid if b"traymenu.py" in f.read() else None
    except (OSError, ValueError, IndexError):
        return None


def close_media():
    """Slide the media card back into the notification panel. True if there was one."""
    pid = running(MEDIA_PIDFILE)
    if not pid:
        return False
    os.kill(pid, signal.SIGTERM)
    for _ in range(50):
        if not running(MEDIA_PIDFILE):
            break
        time.sleep(0.01)
    return True


def show_media():
    """The media card. It leaves by itself when the notification panel closes."""
    with open(MEDIA_PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    load_css()
    from traymenu_media import MediaCard
    card = MediaCard()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, card.close_card)
    Gtk.main()


def main():
    sys.modules["traymenu"] = sys.modules["__main__"]  # share this module with the panels
    modes = ("wifi", "bluetooth", "audio", "battery", "clock", "system", "theme", "webcam",
             "awake", "wallpaper", "display", "keys", "capture", "tailscale", "notifications")
    if len(sys.argv) != 2 or sys.argv[1] not in modes:
        sys.exit("usage: traymenu.py " + "|".join(modes))
    mode = sys.argv[1]
    if replace_running(mode):
        return
    had_media = close_media()
    if mode == "notifications":
        swaync("--toggle-panel")
        if not had_media:  # the panel was closed, so this opened it
            show_media()
        return
    swaync("--close-panel")
    with open(PIDFILE, "w") as f:
        f.write(f"{os.getpid()} {mode}")
    load_css()
    if mode == "audio":
        from traymenu_audio import AudioPanel as cls
    elif mode == "battery":
        from traymenu_battery import BatteryPanel as cls
    elif mode == "clock":
        from traymenu_clock import ClockPanel as cls
    elif mode == "system":
        from traymenu_system import SystemPanel as cls
    elif mode == "theme":
        from traymenu_theme import ThemePanel as cls
    elif mode == "webcam":
        from traymenu_webcam import WebcamPanel as cls
    elif mode == "awake":
        from traymenu_awake import AwakePanel as cls
    elif mode == "wallpaper":
        from traymenu_wallpaper import WallpaperPanel as cls
    elif mode == "display":
        from traymenu_display import DisplayPanel as cls
    elif mode == "capture":
        from traymenu_capture import CapturePanel as cls
    elif mode == "tailscale":
        from traymenu_tailscale import TailscalePanel as cls
    elif mode == "keys":
        from traymenu_keys import KeysPanel as cls
    else:
        cls = {"wifi": WifiPanel, "bluetooth": BluetoothPanel}[mode]
    panel = cls()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, panel.close_panel)
    panel.show_all()
    panel.set_focus(None)
    Gtk.main()


if __name__ == "__main__":
    main()
