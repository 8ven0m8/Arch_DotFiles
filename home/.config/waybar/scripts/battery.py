#!/usr/bin/python3
"""Warns when the battery gets low: a notification at 20%, and one that stays at 10%.

Started by hyprland.lua. UPower reports the changes, so this sleeps the rest of the time.
Plugging in takes the warning away again. At 10% it also ends server mode.
"""
import fcntl
import os
import subprocess

from gi.repository import Gio, GLib

LEVELS = (10, 20)
UPOWER, DEVICE = "org.freedesktop.UPower", "/org/freedesktop/UPower/devices/DisplayDevice"
NOTES = ("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications")
DISCHARGING = 2


def duration(seconds):
    minutes = round(seconds / 60)
    h, m = divmod(minutes, 60)
    hours = f"{h} hour{'s' if h > 1 else ''}" if h else ""
    return " ".join(p for p in (hours, f"{m} minute{'s' if m > 1 else ''}" if m else "") if p)


class Watch:
    def __init__(self):
        self.warned = 101  # the lowest level warned about since the charger was last in
        self.note = 0
        self.session = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.battery = Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, None, UPOWER,
                                                      DEVICE, UPOWER + ".Device")
        self.battery.connect("g-properties-changed", lambda *_: self.look())
        self.look()

    def get(self, name):
        value = self.battery.get_cached_property(name)
        return value.unpack() if value else 0

    def call(self, method, args):
        try:
            return self.session.call_sync(*NOTES, method, args, None, Gio.DBusCallFlags.NONE, 5000, None).unpack()
        except GLib.Error:
            return None

    @staticmethod
    def end_server_mode():
        """So that a closed laptop goes to sleep instead of running until it is empty."""
        if subprocess.run(["systemctl", "--user", "is-active", "--quiet", "server-mode.service"]).returncode == 0:
            subprocess.Popen([os.path.join(os.path.dirname(os.path.realpath(__file__)), "awake.py"), "server", "off"])

    def look(self):
        if not self.get("IsPresent"):
            return
        if self.get("State") != DISCHARGING:
            self.warned = 101
            if self.note:
                self.call("CloseNotification", GLib.Variant("(u)", (self.note,)))
                self.note = 0
            return
        percent = self.get("Percentage")
        level = next((n for n in LEVELS if percent <= n), None)
        if level and level < self.warned:
            left = self.get("TimeToEmpty")
            text = f"{percent:.0f}% left" + (f", about {duration(left)}" if left >= 60 else "")
            urgent = level == LEVELS[0]
            hints = {"urgency": GLib.Variant("y", 2 if urgent else 1)}
            sent = self.call("Notify", GLib.Variant("(susssasa{sv}i)", (
                "Battery", self.note, "", "Plug in the charger" if urgent else "Battery low", text, [], hints,
                0 if urgent else 15000)))
            if urgent:
                self.end_server_mode()
            if sent:  # else try again with the next change
                self.note, self.warned = sent[0], level


if __name__ == "__main__":
    lock = open(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}") + "/waybar-battery.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit  # already running
    watch = Watch()
    GLib.MainLoop().run()
