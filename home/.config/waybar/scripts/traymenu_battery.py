"""Battery and power panel for traymenu.py."""
import glob
import os
import subprocess

from gi.repository import Gio, GLib, Gtk

from traymenu import LivePanel, button, label

PPD = ("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles",
       "org.freedesktop.UPower.PowerProfiles")
PROFILES = {"power-saver": "Power saver", "balanced": "Balanced", "performance": "Performance"}
MODES = {
    "Custom": ("Limited", "uses the limit above"),
    "Standard": ("Standard", "charges to 100%"),
    "Adaptive": ("Adaptive", "learns your habits"),
    "Fast": ("Fast", "more battery wear"),
    "Trickle": ("Mostly plugged in", "gentlest"),
}
# Limits enforced by the kernel's dell-laptop driver.
START_MIN, START_MAX, END_MIN, END_MAX, GAP = 50, 95, 55, 100, 5

# Runs as root: $1 battery dir, $2 mode, $3 start, $4 end.
# The driver checks each threshold against the other one as it is written, so
# start is dropped to its minimum first; otherwise lowering the limit is ignored.
# TLP's config is kept in step so it cannot bring an old limit back.
APPLY = """set -e
if [ "$2" = Custom ]; then
  echo 50 > "$1/charge_control_start_threshold"
  echo "$4" > "$1/charge_control_end_threshold"
  echo "$3" > "$1/charge_control_start_threshold"
fi
echo "$2" > "$1/charge_types"
if [ -f /etc/tlp.conf ]; then
  sed -i -e "s/^START_CHARGE_THRESH_BAT0=.*/START_CHARGE_THRESH_BAT0=$3/" \
         -e "s/^STOP_CHARGE_THRESH_BAT0=.*/STOP_CHARGE_THRESH_BAT0=$4/" /etc/tlp.conf
fi
"""

# The CPU's limit for short bursts. 30 W runs much cooler than Dell's 64 W for
# almost no lost speed. The rule sets it again at each startup.
BURST = 30
POWERCAP = "/sys/class/powercap"
ZONES = ("intel-rapl:0", "intel-rapl-mmio:0")
BURST_RULE = "/etc/udev/rules.d/90-cpu-burst-limit.rules"

# Runs as root: $1 microwatts, or "off" for the original limit, $2 powercap dir, $3 rule file.
SET_BURST = """set -e
old=$(sed -n 's/^# Original: \\([0-9][0-9]*\\)$/\\1/p' "$3" 2>/dev/null || true)
[ -n "$old" ] || old=$(cat "$2/intel-rapl:0/constraint_1_power_limit_uw")
if [ "$1" = off ]; then
  new=$old
  rm -f "$3"
else
  new=$1
  {
    echo "# Made by the battery tray: limits short CPU power bursts at each startup."
    echo "# Original: $old"
    echo "ACTION==\\"add\\", SUBSYSTEM==\\"powercap\\", KERNEL==\\"intel-rapl:0|intel-rapl-mmio:0\\", ATTR{constraint_1_power_limit_uw}=\\"$new\\""
  } > "$3"
  chmod 644 "$3"
fi
for z in "$2/intel-rapl:0" "$2/intel-rapl-mmio:0"; do
  [ ! -e "$z/constraint_1_power_limit_uw" ] || echo "$new" > "$z/constraint_1_power_limit_uw"
done
udevadm control --reload || true
"""


def sysfs(path, default=""):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def number(path):
    try:
        return int(sysfs(path))
    except ValueError:
        return 0


def duration(seconds):
    h, m = divmod(round(seconds / 60), 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def read_burst():
    """{"now", "full" (watts), "saved"}, or None if this CPU has no such limit."""
    now = [number(f"{POWERCAP}/{z}/constraint_1_power_limit_uw") for z in ZONES
           if sysfs(f"{POWERCAP}/{z}/constraint_1_name") == "short_term"]
    now = [n for n in now if n]
    if not now:
        return None
    rule = sysfs(BURST_RULE)
    old = next((int(line.split(":")[1]) for line in rule.splitlines()
                if line.startswith("# Original: ")), max(now))
    return {"now": round(max(now) / 1e6), "full": round(old / 1e6), "saved": bool(rule)}


class PowerProfiles:
    """Power mode support, shared with the CPU panel. Needs self.bus."""

    def props(self, name, path, iface):
        try:
            return self.bus.call_sync(
                name, path, "org.freedesktop.DBus.Properties", "GetAll",
                GLib.Variant("(s)", (iface,)), None, Gio.DBusCallFlags.NONE, 2000, None
            ).unpack()[0]
        except GLib.Error:
            return {}

    def profile_buttons(self, ppd):
        """The power modes side by side, with the current one highlighted."""
        box = Gtk.Box(homogeneous=True)
        for p in ppd["Profiles"]:
            key = p["Profile"]
            style = ("chosen",) if key == ppd["ActiveProfile"] else ()
            box.pack_start(button(PROFILES.get(key, key), lambda k=key: self.set_profile(k), *style),
                           True, True, 0)
        self.list.pack_start(box, False, False, 0)

    def set_profile(self, key):
        def done(bus, res):
            try:
                bus.call_finish(res)
                self.say("")
            except GLib.Error as e:
                self.say(e.message, error=True)
            self.queue_refresh()

        self.bus.call(PPD[0], PPD[1], "org.freedesktop.DBus.Properties", "Set",
                      GLib.Variant("(ssv)", (PPD[2], "ActiveProfile", GLib.Variant("s", key))),
                      None, Gio.DBusCallFlags.NONE, 5000, None, done)


class BatteryPanel(PowerProfiles, LivePanel):
    title = "󰁹  Battery"
    has_scan = False
    has_switch = False
    footer = "󰐥  Power menu"
    settings_cmd = ["wlogout"]

    def __init__(self):
        super().__init__()
        self.bat = next(iter(sorted(glob.glob("/sys/class/power_supply/BAT*"))), None)
        self.light = next(iter(glob.glob("/sys/class/backlight/*")), None)
        self.want = None  # limit being edited: [start, end]
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        for name in (PPD[0], "org.freedesktop.UPower"):
            self.bus.signal_subscribe(name, "org.freedesktop.DBus.Properties",
                                      "PropertiesChanged", None, None,
                                      Gio.DBusSignalFlags.NONE, self.queue_refresh)
        self._refresh()
        GLib.timeout_add_seconds(5, lambda: (self.queue_refresh(), True)[1])

    # --- state ------------------------------------------------------------
    def read(self):
        d = {"ppd": self.props(*PPD), "bat": None, "light": 0, "burst": read_burst()}
        if self.light:
            top = number(self.light + "/max_brightness") or 1
            d["light"] = round(number(self.light + "/brightness") * 100 / top)
        if self.bat:
            b = self.bat
            types = sysfs(b + "/charge_types").split()
            up = self.props("org.freedesktop.UPower",
                            "/org/freedesktop/UPower/devices/battery_" + os.path.basename(b),
                            "org.freedesktop.UPower.Device")
            d["bat"] = {
                "level": number(b + "/capacity"),
                "status": sysfs(b + "/status"),
                "ac": any(sysfs(p + "/type") == "Mains" and sysfs(p + "/online") == "1"
                          for p in glob.glob("/sys/class/power_supply/*")),
                "start": number(b + "/charge_control_start_threshold"),
                "end": number(b + "/charge_control_end_threshold"),
                "modes": [t.strip("[]") for t in types],
                "mode": next((t.strip("[]") for t in types if t.startswith("[")), None),
                "full": up.get("EnergyFull", 0),
                "design": up.get("EnergyFullDesign", 0),
                "watts": number(b + "/voltage_now") * number(b + "/current_now") / 1e12,
                "temp": number(b + "/temp") / 10,
                "left": up.get("TimeToEmpty", 0),
                "until": up.get("TimeToFull", 0),
            }
        return d

    def structure(self, d):
        b = d["bat"]
        return (d["ppd"].get("ActiveProfile"), d["ppd"].get("PerformanceDegraded"),
                b and (b["start"], b["end"], b["mode"]), d["burst"])

    def values(self, d):
        v = {"light": d["light"]}
        if self.want:
            v.update(start=self.want[0], end=self.want[1])
        return v

    def update(self, d):
        super().update(d)
        b = d["bat"]
        if not b:
            return
        limited = b["mode"] == "Custom"
        if b["status"] == "Charging":
            text = "Charging" + (f", {duration(b['until'])} left" if b["until"] else "")
        elif b["status"] == "Discharging":
            text = "On battery" + (f", {duration(b['left'])} left" if b["left"] else "")
        elif b["ac"] and limited and b["level"] >= b["start"]:
            text = f"Plugged in, holding (limit {b['end']}%)"
        else:
            text = "Plugged in, " + b["status"].lower()
        self.headline.set_text(f"{b['level']}%  {text}")
        details = []
        if b["design"]:
            details.append(f"Health {b['full'] * 100 / b['design']:.0f}% "
                           f"({b['full']:.0f} of {b['design']:.0f} Wh)")
        if b["watts"] >= 0.1:
            details.append(f"{b['watts']:.1f} W")
        if b["temp"]:
            details.append(f"{b['temp']:.0f}°C")
        self.details.set_text("  ·  ".join(details))

    # --- layout -----------------------------------------------------------
    def build(self, d):
        b = d["bat"]
        self.headline = label("", "title")
        self.details = label("", "dim")
        for w in (self.headline, self.details):
            w.set_margin_start(4)
            self.list.pack_start(w, False, False, 2)
        if not b:
            self.headline.set_text("No battery found")

        ppd = d["ppd"]
        self.section("Power mode")
        if not ppd:
            self.section("The power profiles service is not running")
        else:
            self.profile_buttons(ppd)
        if ppd.get("PerformanceDegraded"):
            self.section("Performance reduced: " + ppd["PerformanceDegraded"])

        burst = d["burst"]
        if burst and burst["full"] > BURST:
            self.section("CPU power bursts")
            box = Gtk.Box(homogeneous=True)
            for text, watts in (("Cooler", BURST), ("Full", burst["full"])):
                style = ("chosen",) if watts == burst["now"] else ()
                box.pack_start(button(f"{text} ({watts} W)", lambda w=watts: self.set_burst(w), *style),
                               True, True, 0)
            self.list.pack_start(box, False, False, 0)

        if self.light:
            self.section("Screen brightness")
            self.slider("light", "󰃟", 1, 100, self.set_light)

        if b and b["mode"] and b["end"]:
            if not self.want:
                self.want = [b["start"], b["end"]]
            self.section("Charge limit")
            self.slider("end", "Stop at  ", END_MIN, END_MAX, lambda v: self.edit(1, v))
            self.slider("start", "Resume at", START_MIN, START_MAX, lambda v: self.edit(0, v))
            self.apply_btn = button("Apply limit", lambda: self.apply("Custom"), "active")
            self.apply_btn.set_halign(3)  # Gtk.Align.CENTER
            self.list.pack_start(self.apply_btn, False, False, 2)
            self.sync_apply()
            self.section("Charging mode")
            for key in MODES:
                if key in b["modes"]:
                    name, hint = MODES[key]
                    self.row("󰄬" if key == b["mode"] else " ", name, hint,
                             lambda k=key: self.apply(k), active=key == b["mode"])

    # --- actions ----------------------------------------------------------
    def set_light(self, value):
        subprocess.run(["brightnessctl", "-q", "-d", os.path.basename(self.light),
                        "set", f"{value}%"], check=False)

    def set_burst(self, watts):
        burst = self.data["burst"]
        if watts == burst["now"] and burst["saved"] == (watts == BURST):
            return

        def done(code, err):
            now = read_burst()
            if code == 126:
                self.say("Cancelled, nothing changed")
            elif code:
                self.say(err or "Could not change the CPU limit", error=True)
            elif now["now"] != watts:
                self.say(f"The laptop kept {now['now']} W", error=True)
            else:
                self.say(f"CPU bursts now stop at {watts} W, also after a restart")
            self.queue_refresh()

        self.as_root(SET_BURST, (str(watts * 10**6) if watts == BURST else "off", POWERCAP, BURST_RULE), done)

    def edit(self, which, value):
        """Move one threshold, pushing the other to keep the gap the driver needs."""
        self.want[which] = value
        if which == 1:
            self.want[0] = min(self.want[0], value - GAP)
        else:
            self.want[1] = max(self.want[1], value + GAP)
        self.update(self.data)
        self.sync_apply()

    def sync_apply(self):
        b = self.data["bat"]
        self.apply_btn.set_sensitive(
            b["mode"] != "Custom" or self.want != [b["start"], b["end"]])

    def apply(self, mode):
        b = self.data["bat"]
        start, end = self.want
        if mode == b["mode"] and (mode != "Custom" or [start, end] == [b["start"], b["end"]]):
            return
        if mode != "Custom":
            start, end = START_MAX, END_MAX  # only used for TLP's config
        self.as_root(APPLY, (self.bat, mode, str(start), str(end)),
                     lambda code, err: self.applied(code, err, (mode, start, end)))

    def applied(self, code, err, wanted):
        mode, start, end = wanted
        now = self.read()["bat"]
        if code == 126:
            self.say("Cancelled, nothing changed")
        elif code:
            self.say(err or "Could not change the charge setting", error=True)
        elif now["mode"] != mode or (mode == "Custom" and [now["start"], now["end"]] != [start, end]):
            self.say(f"The laptop kept {now['mode']}, {now['start']}-{now['end']}%", error=True)
        else:
            self.say(f"Charging now stops at {end}%" if mode == "Custom"
                     else f"Charging mode: {MODES[mode][0]}")
        self.queue_refresh()
