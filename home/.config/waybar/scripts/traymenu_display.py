"""Display panel (the middle of the bar) for traymenu.py. The work is done by displays.py.

Keyboard: the arrows move between the controls and move sliders, Enter chooses, Esc closes.
"""
import os
import subprocess
import sys
import threading
import time

from gi.repository import Gdk, GLib, Gtk

import displays
from traymenu import PIDFILE, KeyPanel, button, key_hints, label

LAYOUTS = (("laptop", "Laptop"), ("extend", "Extend"), ("mirror", "Mirror"), ("external", "External"))
PLACES = (("left", "Left"), ("right", "Right"), ("above", "Above"), ("below", "Below"))
TURNS = ((0, "Normal"), (1, "90°"), (2, "180°"), (3, "270°"))
NIGHT = (("off", "Off"), ("on", "On"), ("auto", "6 PM to 6 AM"))
DDC = (("brightness", "Brightness", "󰃟"), ("contrast", "Contrast", "󰆗"), ("volume", "Monitor volume", "󰕾"))
SETUP = "pacman -S --needed --noconfirm ddcutil && modprobe i2c-dev && udevadm trigger && udevadm settle"


def hertz(value):
    return f"{value:g} Hz" if abs(value - round(value)) > 0.1 else f"{round(value)} Hz"


class DisplayPanel(KeyPanel):
    title = "󰍹  Displays"
    side = "center"
    has_scan = False
    has_switch = False
    footer = None
    max_height = 760

    def __init__(self):
        super().__init__()
        self.chosen = None  # which screen is shown below
        self.ddc = {}  # port: None while asking, or {"bus": .., "values": {what: (value, highest)}}
        self.sending, self.wake = {}, threading.Condition()
        self.unsaved = {}  # slider: value, until it has been saved
        self.save_timer = 0
        self.before_form = None  # where the keyboard was when the question came up
        self.countdown = None
        self._refresh()
        here = next((m for m in self.data["screens"] if m["focused"]), None)
        if here and here["key"] != self.chosen:
            self.choose(here["key"])
        threading.Thread(target=self.send_ddc, daemon=True).start()
        GLib.timeout_add_seconds(2, lambda: (self.queue_refresh(), True)[1])
        GLib.timeout_add(250, self.tick)
        GLib.idle_add(self.focus_start)

    # --- state ------------------------------------------------------------
    def read(self):
        settings, screens = displays.load(), displays.monitors()
        if screens and self.chosen not in [m["key"] for m in screens]:
            self.chosen = screens[0]["key"]
        self.find_ddc(screens)
        settings["night"]["warmth"] = self.unsaved.get("warmth", settings["night"]["warmth"])
        saved = settings["screens"].get(self.chosen, {})
        return {"nits": self.unsaved.get("nits", saved.get("nits", displays.NITS)), "screens": screens, "layout": displays.layout(screens), "night": settings["night"],
                "light": displays.light(), "chosen": self.chosen, "ready": displays.ddc_ready()}

    def structure(self, d):
        d = {k: v for k, v in d.items() if k not in ("light", "nits")}
        d["night"] = d["night"]["mode"]
        d["ddc"] = {port: v and sorted(v["values"]) for port, v in self.ddc.items()}
        d["screens"] = [{k: v for k, v in m.items() if k != "focused"} for m in d["screens"]]
        return d

    def values(self, d):
        values = {"light": d["light"] or 0, "warmth": d["night"]["warmth"], "nits": d["nits"]}
        m = self.current(d)
        ddc = self.ddc.get(m["port"]) if m else None
        for what, (value, top) in (ddc["values"] if ddc else {}).items():
            values[what] = round(value * 100 / top)
        return values

    def current(self, d):
        return next((m for m in d["screens"] if m["key"] == self.chosen), None)

    # --- layout -----------------------------------------------------------
    def choices(self, options, chosen, action, columns=4):
        grid = Gtk.Grid(column_homogeneous=True)
        for i, (value, text) in enumerate(options):
            style = ("small", "chosen") if value == chosen else ("small",)
            b = button(text, lambda v=value: action(v), *style)
            b.set_hexpand(True)
            grid.attach(b, i % columns, i // columns, 1, 1)
        self.list.pack_start(grid, False, False, 0)

    def note(self, text):
        w = label(text, "dim")
        w.set_line_wrap(True)
        w.set_max_width_chars(44)
        w.set_ellipsize(0)
        w.set_margin_start(4)
        self.list.pack_start(w, False, False, 2)

    def build(self, d):
        several = len(d["screens"]) > 1
        laptop = any(m["laptop"] for m in d["screens"])
        if several and laptop:
            self.section("Use")
            self.choices(LAYOUTS, d["layout"], self.set_layout)
        if several:
            self.section("Screen")
            self.choices([(m["key"], m["name"]) for m in d["screens"]], self.chosen, self.choose, 2)
            self.list.pack_start(Gtk.Separator(), False, False, 0)
        m = self.current(d)
        if m:
            self.screen(m, d, several and laptop)
        else:
            self.note("No screens found")
        self.list.pack_start(Gtk.Separator(), False, False, 0)
        self.section("Night light")
        self.choices(NIGHT, d["night"]["mode"], self.set_night, 3)
        if d["night"]["mode"] != "off":
            self.slider("warmth", "󰖔", 0, 100, self.set_warmth)
        if not several:
            self.note("Plug in a monitor to see its controls here.")
        self.list.pack_start(key_hints(("Super+Alt+D", "open"), ("←↑↓→", "move"), ("Enter", "choose"),
                                       ("Esc", "close")), False, False, 0)

    def screen(self, m, d, beside_laptop):
        if not m["on"]:
            self.note(f"{m['name']} is off.")
            return
        title = label(m["name"], "title")
        title.set_margin_start(4)
        self.list.pack_start(title, False, False, 2)
        self.note(f"{m['w']} x {m['h']}  ·  {hertz(m['hz'])}  ·  {m['port']}")
        if m["laptop"]:
            if d["light"] is not None:
                self.section("Brightness")
                self.slider("light", "󰃟", 1, 100, displays.set_light)
        else:
            self.monitor_controls(m, d)
        if m["mirror"]:
            self.note("It shows the same picture as the laptop screen.")
            return
        if m["can_hdr"]:
            self.section("HDR")
            self.choices(((False, "Off"), (True, "On")), m["hdr"], lambda v: self.change(m, hdr=v))
            if m["hdr"]:
                self.section("Brightness of everything that isn't HDR")
                self.slider("nits", "󰃠", 80, 400, lambda v: self.save_later("nits", v), unit="")
        if not m["laptop"] and beside_laptop and d["layout"] == "extend":
            self.section("Where it stands, seen from the laptop")
            self.choices(PLACES, displays.place(m, d["screens"]), lambda v: self.change(m, place=v))
        sizes = list(dict.fromkeys(a[:2] for a in m["modes"]))
        if len(sizes) > 1:
            now = (m["w"], m["h"])
            shown = sizes[:9] if now in sizes[:9] else sizes[:8] + [now]
            self.section("Resolution")
            self.choices([(s, f"{s[0]}x{s[1]}") for s in shown], now, lambda v: self.set_size(m, v), 3)
        rates = [a[2] for a in m["modes"] if a[:2] == (m["w"], m["h"])]
        if len(rates) > 1:
            self.section("Refresh rate")
            near = min(rates, key=lambda r: abs(r - m["hz"]))
            self.choices([(r, hertz(r)) for r in rates], near, lambda v: self.set_mode(m, m["w"], m["h"], v))
        self.section("Size of text and windows")
        self.choices([(s, f"{round(s * 100)}%") for s in displays.scales(m)], m["scale"],
                     lambda v: self.change(m, scale=v))
        self.section("Rotation")
        self.choices(TURNS, m["transform"], lambda v: self.change(m, transform=v))

    def monitor_controls(self, m, d):
        ddc = self.ddc.get(m["port"])
        if not d["ready"]:
            self.note("Brightness and contrast need a small program, ddcutil. This installs it.")
            self.list.pack_start(button("󰒓  Set up monitor controls", self.set_up, "active"), False, False, 0)
        elif ddc is None:
            self.note("Asking the monitor what it can do…")
        elif not ddc["values"]:
            self.note("This monitor doesn't allow brightness control over the cable. Some have a "
                      "DDC/CI setting in their own menu that turns it on.")
        else:
            for what, text, icon in DDC:
                if what in ddc["values"]:
                    self.section(text)
                    self.slider(what, icon, 0, 100, lambda v, w=what: self.set_ddc(m["port"], w, v))

    # --- monitor brightness: slow, so it is done in the background --------
    def find_ddc(self, screens):
        wanted = [m["port"] for m in screens if not m["laptop"] and m["on"]]
        for port in [p for p in self.ddc if p not in wanted]:
            del self.ddc[port]  # ask again when it comes back
        new = [p for p in wanted if p not in self.ddc]
        if not new or not displays.ddc_ready():
            return
        self.ddc.update(dict.fromkeys(new))

        def ask():
            buses = displays.ddc_buses()
            for port in new:
                bus = buses.get(port)
                GLib.idle_add(found, port, bus, displays.ddc_read(bus) if bus else {})

        def found(port, bus, values):
            if port in self.ddc:
                self.ddc[port] = {"bus": bus, "values": values}
                self.queue_refresh()

        threading.Thread(target=ask, daemon=True).start()

    def set_ddc(self, port, what, percent):
        ddc = self.ddc.get(port)
        if not ddc or what not in ddc["values"]:
            return
        top = ddc["values"][what][1]
        value = round(percent * top / 100)
        ddc["values"][what] = (value, top)
        with self.wake:
            self.sending[(ddc["bus"], what)] = value  # only the newest value matters
            self.wake.notify()

    def send_ddc(self):
        while True:
            with self.wake:
                while not self.sending:
                    self.wake.wait()
                (bus, what), value = self.sending.popitem()
            if not displays.ddc_set(bus, what, value):
                GLib.idle_add(self.say, "The monitor didn't answer.", True)

    def set_up(self):
        def done(code, error):
            if code == 0:
                self.say("Done")
            elif code in (126, 127):
                self.say("Cancelled")
            else:
                self.say("Could not install it: " + (error.splitlines() or ["unknown error"])[-1], error=True)
            self.queue_refresh()
        self.say("Installing…")
        self.as_root(SETUP, [], done)

    # --- actions ----------------------------------------------------------
    def choose(self, key):
        self.save_now()  # a waiting value belongs to the screen shown until now
        self.chosen = key
        self._refresh()

    def try_out(self, change):
        error = displays.try_out(change)
        if error:
            self.say(error, error=True)
        self.queue_refresh()

    def change(self, m, **new):
        self.try_out(lambda s: s["screens"][m["key"]].update(new))

    def set_mode(self, m, w, h, hz):
        def change(s):
            old = s["screens"][m["key"]]
            fits = displays.scales(dict(m, w=w, h=h, scale=1))
            scale = old["scale"] if old["scale"] in fits else min(fits, key=lambda x: abs(x - old["scale"]))
            old.update(mode=f"{w}x{h}@{hz}", w=w, h=h, scale=scale)
        self.try_out(change)

    def set_size(self, m, size):
        self.set_mode(m, *size, max(a[2] for a in m["modes"] if a[:2] == size))

    def set_layout(self, name):
        if name == self.data["layout"]:
            return

        def change(s):
            s["layout"] = name
            for m in self.data["screens"]:
                s["screens"][m["key"]]["on"] = True
        self.try_out(change)
        # The screen this panel is on may be gone now, so open it again where the focus is.
        GLib.timeout_add(900, self.reopen)

    def reopen(self):
        try:
            os.unlink(PIDFILE)  # or the new one would close this one and stop there
        except OSError:
            pass
        subprocess.Popen([os.path.join(os.path.dirname(os.path.abspath(__file__)), "traymenu.py"), "display"],
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        sys.stdout.flush()
        os._exit(0)

    def set_night(self, mode):
        error = displays.set_night(mode, self.data["night"]["warmth"])
        self.say(error, error=bool(error))
        self.queue_refresh()

    def set_warmth(self, warmth):
        if self.data["night"]["mode"] == "on" or displays.is_night():
            displays.show_warmth(warmth)
        self.save_later("warmth", warmth)

    def save_later(self, what, value):
        """Once the slider has come to rest."""
        self.unsaved[what] = value
        if self.save_timer:
            GLib.source_remove(self.save_timer)
        self.save_timer = GLib.timeout_add(500, self.save_sliders)

    def save_now(self):
        if self.save_timer:
            GLib.source_remove(self.save_timer)
            self.save_sliders()

    def save_sliders(self):
        self.save_timer = 0
        values, self.unsaved = self.unsaved, {}
        error = ""
        if "warmth" in values:
            settings = displays.load()
            settings["night"]["warmth"] = values["warmth"]
            try:
                displays.save(settings)
                displays.write_night(settings["night"])
            except OSError as e:
                error = f"Could not save: {e}"
        if "nits" in values:
            error = displays.set_nits(self.chosen, values["nits"]) or error
        if error:
            self.say(error, error=True)
        return False

    def close_panel(self, *_):
        self.save_now()
        return super().close_panel()

    # --- keep or go back --------------------------------------------------
    def tick(self):
        p = displays.pending()
        left = round(p["until"] - time.time()) if p else 0
        if left > 0:
            text = f"Keep this?  {left} s"
            if self.countdown:
                self.countdown.set_text(text)
            else:
                self.countdown = label(text, expand=True)
                line = Gtk.Box(spacing=4)
                line.pack_start(self.countdown, True, True, 4)
                line.pack_start(button("Go back", self.go_back, "danger"), False, False, 0)
                line.pack_start(button("Keep", self.keep, "active"), False, False, 0)
                self.show_form(Gtk.Separator(), line)
        elif self.countdown:
            self.close_form()
            self.queue_refresh()
        return True

    def show_form(self, *widgets):
        """With the keyboard, go to Keep, and afterwards back to where it was."""
        self.before_form = self.position()
        super().show_form(*widgets)
        if self.before_form:
            self.cards()[0][-1][-1].grab_focus()
        else:
            self.set_focus(None)

    def close_form(self):
        self.countdown = None
        super().close_form()
        if self.before_form:
            self.focus_at(self.before_form)

    def keep(self):
        displays.keep()
        self.close_form()

    def go_back(self):
        error = displays.go_back()
        self.close_form()
        self.say(error, error=bool(error))
        self.queue_refresh()

    def on_key(self, w, event):
        if self.countdown and event.keyval == Gdk.KEY_Escape:  # the change then undoes itself
            self.close_form()
        return super().on_key(w, event)
