"""Keep-awake panel (the eye button) for traymenu.py. The work is done by awake.py."""
import math
import time

from gi.repository import GLib, Gtk

import awake
from traymenu import LivePanel, button, label

DURATIONS = ((30, "30m"), (60, "1h"), (120, "2h"), (240, "4h"), (0, "No limit"))
TIMES = (
    ("lock", "Lock the screen after", ((5, "5m"), (10, "10m"), (15, "15m"), (30, "30m"), (60, "1h"), (0, "Never"))),
    ("screen", "Turn the screen off after", ((5, "5m"), (10, "10m"), (15, "15m"), (30, "30m"), (60, "1h"), (0, "Never"))),
    ("sleep", "Go to sleep after", ((15, "15m"), (30, "30m"), (60, "1h"), (120, "2h"), (240, "4h"), (0, "Never"))),
)


def span(minutes):
    hours, rest = divmod(minutes, 60)
    return " ".join(([f"{hours} h"] if hours else []) + ([f"{rest} min"] if rest or not hours else []))


class AwakePanel(LivePanel):
    title = "\U000f0208  Keep awake"
    side = "left"  # its button is on the left of the bar
    has_scan = False
    footer = None
    max_height = 820

    def __init__(self):
        super().__init__()
        self._refresh()
        GLib.timeout_add_seconds(2, lambda: (self.queue_refresh(), True)[1])

    def read(self):
        on, server = awake.is_on(), awake.is_server()
        end = awake.until() if on else 0
        return {"on": on, "server": server, "left": max(math.ceil((end - time.time()) / 60), 1) if end else 0,
                "settings": awake.load()}

    def structure(self, d):
        return d

    def values(self, d):
        return {}

    def choices(self, options, chosen, action):
        box = Gtk.Box()
        for value, text in options:
            style = ("small", "chosen") if value == chosen else ("small",)
            box.pack_start(button(text, lambda v=value: action(v), *style), True, True, 0)
        self.list.pack_start(box, False, False, 0)

    def build(self, d):
        s = d["settings"]
        self.set_switch(d["on"] or d["server"])
        if d["server"]:
            state = "Server mode, until you turn it off"
        elif d["on"]:
            state = "Awake, " + (span(d["left"]) + " left" if d["left"] else "until you turn it off")
        else:
            state = "Timeout, " + (f"locks after {span(s['lock'])} idle" if s["lock"] else "but set to never lock")
        w = label(state)
        w.set_margin_start(4)
        self.list.pack_start(w, False, False, 2)

        self.section("Awake for")
        # With a time running none is marked: the line above shows what is left.
        self.choices(DURATIONS, 0 if d["on"] and not d["left"] else None, self.activate_for)

        self.section("Server mode")
        style = ("small", "chosen") if d["server"] else ("small",)
        self.list.pack_start(button("\U000f048b  " + ("On" if d["server"] else "Turn on"),
                                    lambda: self.set_server(not d["server"]), *style), False, False, 0)
        for text in ("Keeps running with the lid closed.", "Locks, screen off after 1 min or lid close."):
            w = label(text, "dim")
            w.set_margin_start(4)
            self.list.pack_start(w, False, False, 0)

        self.section("After a restart")
        self.choices(((False, "Timeout"), (True, "Awake")), s["startup"], self.set_startup)

        self.list.pack_start(Gtk.Separator(), False, False, 0)
        self.list.pack_start(label("Timeout", "title"), False, False, 0)
        for key, text, options in TIMES:
            self.section(text)
            self.choices(options, s[key], lambda v, k=key: self.set_time(k, v))

    def done(self, error, text=""):
        self.say(error or text, error=bool(error))
        self.queue_refresh()

    def set_power(self, on):
        if awake.is_server():
            self.set_server(False)
        else:
            self.done(awake.set_on(on))

    def activate_for(self, minutes):
        error = awake.set_server(False) if awake.is_server() else ""
        self.done(awake.set_on(True, minutes) or error)

    def set_server(self, on):
        self.done(awake.set_server(on))

    def set_startup(self, on):
        settings = awake.load()
        settings["startup"] = on
        try:
            awake.save(settings)
            self.done("")
        except OSError as e:
            self.done(f"Could not save: {e}")

    def set_time(self, key, minutes):
        settings = awake.load()
        settings[key] = minutes
        self.done(awake.apply_times(settings))
