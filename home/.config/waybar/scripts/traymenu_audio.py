"""Sound panel for traymenu.py. Talks to PipeWire through pactl."""
import json
import os
import subprocess

from gi.repository import Gio, GLib, Gtk

from traymenu import LivePanel, button, die_with_parent, label
from traymenu_snapcast import SnapcastCard

ENV = dict(os.environ, LC_ALL="C")
FULL = 65536  # PulseAudio's raw value for 100%
SNAPSYNC = os.path.expanduser("~/.local/bin/snapsync")  # plays the sound on other devices too


def internal(name):
    """Easy Effects' own plumbing: routing to it by hand makes no sense."""
    return name.startswith(("easyeffects_", "ee_"))


def percent(obj):
    channels = (obj.get("volume") or {}).values()
    return round(max((c["value"] for c in channels), default=0) * 100 / FULL)


def device_name(dev):
    p = dev["properties"]
    if p.get("device.bus") == "pci" and p.get("device.profile.description"):
        return p["device.profile.description"]
    return p.get("device.description") or dev["description"]


def plugged_in(dev):
    ports = {p["name"]: p for p in dev.get("ports") or []}
    port = ports.get(dev.get("active_port"))
    return not port or port.get("availability") != "not available"


def app_name(stream):
    p = stream["properties"]
    return p.get("application.name") or p.get("node.name") or "Unknown app"


class AudioPanel(LivePanel):
    title = "󰕾  Sound"
    has_scan = False
    footer = "󰺢  Sound effects (Easy Effects)"
    settings_cmd = ["easyeffects"]

    def __init__(self):
        super().__init__()
        self.more = False
        self.boost = False
        self.routing = None  # index of the app whose output list is open
        self.syncing = False  # snapsync is at work
        self.snapcast = SnapcastCard(self)  # beside this one
        self._refresh()
        self.events = subprocess.Popen(
            ["pactl", "subscribe"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=ENV, preexec_fn=die_with_parent)
        os.set_blocking(self.events.stdout.fileno(), False)
        GLib.io_add_watch(self.events.stdout.fileno(), GLib.PRIORITY_DEFAULT,
                          GLib.IOCondition.IN | GLib.IOCondition.HUP, self.on_event)
        GLib.timeout_add_seconds(3, self.check_devices)

    def on_event(self, fd, condition):
        if condition & GLib.IOCondition.IN:
            data = os.read(fd, 65536)
            # Every pactl call makes "client" events; reacting to those would loop.
            if any(b"client" not in line for line in data.splitlines()):
                self.queue_refresh()
            return True
        return False

    def check_devices(self):
        """Devices come and go without a sound event."""
        if self.data and self.data["snapcast"]:
            self.queue_refresh()
        return True

    def pactl(self, *args):
        r = subprocess.run(["pactl", *map(str, args)], env=ENV, capture_output=True, text=True)
        if r.returncode:
            self.say(r.stderr.strip() or "That did not work", error=True)
        else:
            self.say("")
        self.queue_refresh()

    # --- state ------------------------------------------------------------
    def read(self):
        def get(*args):
            r = subprocess.run(["pactl", "-f", "json", *args], env=ENV,
                               capture_output=True, text=True, timeout=5)
            return json.loads(r.stdout)

        try:
            raw, info = get("list"), get("info")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None
        sink, source = info["default_sink_name"], info["default_source_name"]

        sync = any(s["name"] == "snapcast" for s in raw["sinks"])

        def usable(dev, default):
            return dev["name"] == default or (not internal(dev["name"]) and plugged_in(dev))

        return {
            "sink": sink,
            "source": source,
            "sinks": [s for s in raw["sinks"] if usable(s, sink)],
            "sources": [s for s in raw["sources"]
                        if not s["name"].endswith(".monitor") and usable(s, source)],
            "sink_names": {s["index"]: s["name"] for s in raw["sinks"]},
            "apps": [s for s in raw["sink_inputs"]
                     if not internal(s["properties"].get("node.name", ""))
                     and s["properties"].get("application.process.binary") != "sd_dummy"],
            "recorders": sorted({app_name(s) for s in raw["source_outputs"]
                                 if not internal(s["properties"].get("node.name", ""))}),
            "cards": raw["cards"],
            "snapcast": self.snapcast.read() if sync else None,
        }

    def structure(self, d):
        if d is None:
            return None
        return (
            d["sink"], d["source"], self.more, self.boost, self.routing, d["recorders"],
            [(s["name"], s["mute"]) for s in d["sinks"] + d["sources"]],
            [(a["index"], a["mute"], a["sink"], app_name(a)) for a in d["apps"]],
            [(c["name"], c["active_profile"]) for c in d["cards"]],
            self.snapcast.structure(d["snapcast"]), self.syncing, self.confirm_forget,
        )

    def values(self, d):
        if d is None:
            return {}
        v = {}
        for kind in ("sink", "source"):
            dev = self.default(d, kind)
            if dev:
                v[kind] = percent(dev)
                v[kind + "-balance"] = round(dev.get("balance", 0) * 100)
        v.update({("app", a["index"]): percent(a) for a in d["apps"]})
        v.update(self.snapcast.values(d["snapcast"]))
        return v

    @staticmethod
    def default(d, kind):
        return next((s for s in d[kind + "s"] if s["name"] == d[kind]), None)

    # --- actions ----------------------------------------------------------
    def set_volume(self, kind, target, channels, value):
        """Scale every channel together so left/right balance is kept."""
        top = max((c["value"] for c in channels.values()), default=0)
        want = value * FULL / 100
        raw = [round(c["value"] * want / top) if top else round(want) for c in channels.values()]
        self.pactl(f"set-{kind}-volume", target, *raw)

    def set_balance(self, sink, value):
        top = max(c["value"] for c in sink["volume"].values())
        left = top if value <= 0 else round(top * (100 - value) / 100)
        right = top if value >= 0 else round(top * (100 + value) / 100)
        self.pactl("set-sink-volume", sink["name"], left, right)

    def set_power(self, on):
        if self.data:
            self.pactl("set-sink-mute", self.data["sink"], 0 if on else 1)

    def set_sync(self, on):
        if self.syncing:
            return

        def finished(proc, res):
            _ok, _out, err = proc.communicate_utf8_finish(res)
            self.syncing = False
            self.say("" if proc.get_successful() else (err or "").strip() or "That did not work",
                     error=not proc.get_successful())
            self.queue_refresh()

        try:
            proc = Gio.Subprocess.new([SNAPSYNC, "on" if on else "off"],
                                      Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_PIPE)
        except GLib.Error as e:
            self.say(e.message, error=True)
            return
        self.syncing = True
        self.queue_refresh()
        proc.communicate_utf8_async(None, None, finished)

    def toggle(self, attr, value=None):
        current = getattr(self, attr)
        setattr(self, attr, (not current) if value is None else
                (None if current == value else value))
        self.queue_refresh()

    # --- layout -----------------------------------------------------------
    def build(self, d):
        if d is None:
            self.section("Sound server is not responding")
            return
        sink, source = self.default(d, "sink"), self.default(d, "source")
        self.set_switch(bool(sink) and not sink["mute"])

        self.section("Output")
        if sink:
            limit = 150 if self.boost or percent(sink) > 100 else 100
            self.slider(
                "sink", "󰝟" if sink["mute"] else "󰕾", 0, limit,
                lambda v: self.set_volume("sink", sink["name"], self.fresh("sink"), v),
                on_icon=lambda: self.pactl("set-sink-mute", sink["name"], "toggle"))
        for s in d["sinks"]:
            on = s["name"] == d["sink"]
            self.row("󰄬" if on else " ", device_name(s), "muted" if s["mute"] else "",
                     lambda n=s["name"]: self.pactl("set-default-sink", n), active=on)

        if os.access(SNAPSYNC, os.X_OK):
            self.sync_controls(bool(d["snapcast"]))
        self.snapcast.build(d["snapcast"])

        self.section("Input")
        if source:
            self.slider(
                "source", "󰍭" if source["mute"] else "󰍬", 0, 100,
                lambda v: self.set_volume("source", source["name"], self.fresh("source"), v),
                on_icon=lambda: self.pactl("set-source-mute", source["name"], "toggle"))
        for s in d["sources"]:
            on = s["name"] == d["source"]
            self.row("󰄬" if on else " ", device_name(s), "muted" if s["mute"] else "",
                     lambda n=s["name"]: self.pactl("set-default-source", n), active=on)
        if d["recorders"]:
            self.list.pack_start(label("  󰻃 In use by " + ", ".join(d["recorders"]), "error"),
                                 False, False, 2)

        if d["apps"]:
            self.section("Apps")
        for a in d["apps"]:
            self.app_row(d, a)

        self.list.pack_start(
            self.left(button("󰅃  Less" if self.more else "󰅀  More",
                             lambda: self.toggle("more"))), False, False, 4)
        if self.more:
            self.more_controls(d, sink)

    def sync_controls(self, on):
        self.section("Play on other devices too")
        text = "One moment…" if self.syncing else "On" if on else "Turn on"
        self.list.pack_start(button("\U000f04c3  " + text, lambda: self.set_sync(not on),
                                    *(("small", "chosen") if on else ("small",))), False, False, 0)

    def fresh(self, kind, index=None):
        """Current channel volumes, from the latest state rather than build time."""
        if kind == "app":
            obj = next((a for a in self.data["apps"] if a["index"] == index), None)
        else:
            obj = self.default(self.data, kind)
        return obj["volume"] if obj else {}

    def app_row(self, d, a):
        i = a["index"]
        head = Gtk.Box()
        head.pack_start(label(app_name(a), expand=True), True, True, 8)
        where = next((device_name(s) for s in d["sinks"]
                      if s["index"] == a["sink"] and not internal(s["name"])), "Default")
        if len(d["sinks"]) > 1:
            head.pack_end(button(f"󰓃 {where[:16]}", lambda: self.toggle("routing", i)),
                          False, False, 0)
        self.list.pack_start(head, False, False, 0)
        self.slider(
            ("app", i), "󰝟" if a["mute"] else "󰕾", 0, 100,
            lambda v: self.set_volume("sink-input", i, self.fresh("app", i), v),
            on_icon=lambda: self.pactl("set-sink-input-mute", i, "toggle"))
        if self.routing == i:
            for s in d["sinks"]:
                def move(n=s["name"]):
                    self.routing = None
                    self.pactl("move-sink-input", i, n)
                self.row("   󰁔", device_name(s), "", move, active=s["index"] == a["sink"])

    def more_controls(self, d, sink):
        if sink and list(sink["volume"]) == ["front-left", "front-right"]:
            self.section("Balance (left / right)")
            self.slider("sink-balance", "󰓎", -100, 100,
                        lambda v: self.set_balance(self.default(self.data, "sink"), v),
                        on_icon=lambda: self.set_balance(self.default(self.data, "sink"), 0),
                        unit="")
        self.row("󰄲" if self.boost else "󰄱", "Allow volume above 100%", "",
                 lambda: self.toggle("boost"), active=self.boost)
        for c in d["cards"]:
            profiles = [(k, p) for k, p in c["profiles"].items() if p.get("available", True)]
            if len(profiles) < 2:
                continue
            self.section("Mode: " + c["properties"].get("device.description", c["name"]))
            for key, p in sorted(profiles, key=lambda kv: -kv[1].get("priority", 0)):
                on = key == c["active_profile"]
                self.row("󰄬" if on else " ", p["description"], "",
                         lambda n=c["name"], k=key: self.pactl("set-card-profile", n, k),
                         active=on)
