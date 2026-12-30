"""Capture panel for traymenu.py: screenshots and screen recording. capture.py does the work."""
import os
import shutil
import subprocess
import time

from gi.repository import GLib, Gtk

import capture
from traymenu import KeyPanel, button, key_hints, label

PROGRAM = os.path.join(os.path.dirname(os.path.realpath(__file__)), "capture.py")


class CapturePanel(KeyPanel):
    title = "\U000f0e51  Capture"
    side = "left"
    has_scan = False
    has_switch = False
    footer = "\U000f024b  Open recordings"
    settings_cmd = ["xdg-open", capture.VIDEOS]

    def __init__(self):
        super().__init__()
        os.makedirs(capture.VIDEOS, exist_ok=True)
        self._refresh()
        GLib.timeout_add(500, lambda: (self._refresh(), True)[1])
        GLib.idle_add(self.focus_start)

    def read(self):
        return {"now": capture.recording(), "settings": capture.load(),
                "can_record": bool(shutil.which("wf-recorder"))}

    def structure(self, d):
        return bool(d["now"]), d["settings"], d["can_record"]

    def values(self, d):
        return {}

    def update(self, d):
        if d["now"]:
            m, s = divmod(int(time.time() - d["now"]["since"]), 60)
            self.time.set_text(f"\U000f044a  Recording  {m}:{s:02d}")

    def choices(self, options, current, choose):
        box = Gtk.Box(homogeneous=True)
        for value, text in options:
            style = ("chosen",) if value == current else ()
            box.pack_start(button(text, lambda v=value: choose(v), *style), True, True, 0)
        self.list.pack_start(box, False, False, 0)

    def build(self, d):
        s = d["settings"]
        if d["now"]:
            self.time = label("", "title")
            self.time.set_margin_start(4)
            self.list.pack_start(self.time, False, False, 4)
            self.list.pack_start(button("\U000f04db  Stop and save", self.stop, "danger"), False, False, 0)
        self.section("Screenshot")
        self.choices((("area", "\U000f019e  Area"), ("window", "\U000f05af  Window"), ("screen", "\U000f0379  Screen")),
                     None, lambda what: self.start("shot", what))
        self.section("Copy from the screen")
        self.choices((("text", "\U000f113d  Text"), ("colour", "\U000f020a  Colour")), None, self.start)
        if not d["now"]:
            self.section("Record")
            if d["can_record"]:
                self.choices((("area", "\U000f019e  Area"), ("screen", "\U000f0379  Screen")),
                             None, lambda what: self.start("record", what))
                self.section("Sound in recordings")
                self.choices((("none", "None"), ("computer", "Computer"), ("microphone", "Microphone")),
                             s["sound"], lambda v: self.put("sound", v))
            else:
                self.section("Needs one package: sudo pacman -S wf-recorder")
        self.section("Wait first")
        self.choices(((0, "No"), (3, "3 s"), (5, "5 s"), (10, "10 s")), s["delay"], lambda v: self.put("delay", v))
        self.section("After a screenshot")
        self.choices(((False, "Just save"), (True, "Draw or blur")), s["edit"], lambda v: self.put("edit", v))
        self.list.pack_start(key_hints(("Super+Alt+S", "open"), ("+R", "record or stop"), ("+C", "text"), ("+P", "colour")), False, False, 0)

    def put(self, key, value):
        s = capture.load()
        s[key] = value
        try:
            capture.save(s)
        except OSError as e:
            self.say(f"Could not save: {e}", error=True)
        self._refresh()

    def start(self, *command):
        """Close first, and start once the panel is off the screen."""
        subprocess.Popen(["sh", "-c", 'sleep 0.4; exec "$0" "$@"', PROGRAM, *command], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.close_panel()

    def stop(self):
        capture.stop()
        self.close_panel()
