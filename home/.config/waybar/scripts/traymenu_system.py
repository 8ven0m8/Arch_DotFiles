"""CPU and memory panel for traymenu.py."""
import glob
import os
import signal
import time

from gi.repository import Gdk, Gio, GLib, Gtk

from traymenu import LivePanel, button, label
from traymenu_battery import PPD, PowerProfiles, duration, number, sysfs

PSTATE = "/sys/devices/system/cpu/intel_pstate"
SWAPPINESS = "/proc/sys/vm/swappiness"
ROWS = 6
PAGE = os.sysconf("SC_PAGE_SIZE")
ME = os.getuid()
# One program file runs many unrelated scripts, so these are listed by process name.
SHARED = ("python", "node", "bash", "sh", "zsh", "fish", "perl", "ruby", "java", "electron", "bwrap")
# Ending these would take the desktop, the sound or this panel down with them.
PROTECTED = {"Hyprland", "systemd", "(sd-pam)", "waybar", "Xwayland", "swaync", "pipewire",
             "pipewire-pulse", "wireplumber", "dbus-daemon", "dbus-broker", "dbus-broker-launch",
             "dbus-broker-lau", "traymenu.py"}

# Runs as root: $1 no_turbo, $2 max_perf_pct, $3 swappiness.
APPLY = f"""set -e
echo "$1" > {PSTATE}/no_turbo
echo "$2" > {PSTATE}/max_perf_pct
echo "$3" > {SWAPPINESS}
"""


def size(kib):
    return f"{kib / 1048576:.1f} GB" if kib >= 1048576 else f"{kib / 1024:.0f} MB"


def cpu_list(path):
    """Parse the kernel's '0-7,9' format."""
    cpus = []
    for part in sysfs(path).split(","):
        if part:
            low, _, high = part.partition("-")
            cpus += range(int(low), int(high or low) + 1)
    return cpus


def cpu_times():
    """{cpu or 'all': (busy, total)} in clock ticks."""
    out = {}
    with open("/proc/stat") as f:
        for line in f:
            if not line.startswith("cpu"):
                break
            name, *ticks = line.split()
            ticks = [int(t) for t in ticks[:8]]
            total = sum(ticks)
            out[int(name[3:]) if name[3:] else "all"] = (total - ticks[3] - ticks[4], total)
    return out


def memory():
    with open("/proc/meminfo") as f:
        return {k: int(v.split()[0]) for k, v in (line.split(":") for line in f)}


def processes():
    """{pid: (group, uid, start time, cpu ticks, private KiB)}"""
    out = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        base = "/proc/" + pid
        try:
            with open(base + "/stat") as f:
                raw = f.read()
            with open(base + "/statm") as f:
                _, resident, shared, *_ = map(int, f.read().split())
            uid = os.stat(base).st_uid
        except (OSError, ValueError):
            continue  # it exited while we were looking
        name = raw[raw.index("(") + 1:raw.rindex(")")]
        rest = raw[raw.rindex(")") + 2:].split()
        if not resident:
            continue  # kernel thread
        try:
            exe = os.path.basename(os.readlink(base + "/exe")).removesuffix(" (deleted)")
            if not exe.startswith(SHARED):
                name = exe
        except OSError:
            pass  # another user's process
        out[int(pid)] = (name, uid, rest[19], int(rest[11]) + int(rest[12]),
                         max(resident - shared, 0) * PAGE // 1024)
    return out


class SystemPanel(PowerProfiles, LivePanel):
    title = "󰍛  CPU and memory"
    has_scan = False
    has_switch = False
    footer = "󰄪  Open btop"
    settings_cmd = ["kitty", "-e", "btop"]
    max_height = 820

    def __init__(self):
        super().__init__()
        self.sort = "cpu"
        self.more = False
        self.want = None       # limits being edited: [turbo on, max %, swappiness]
        self.hover = False     # don't reorder the list under the pointer
        self.confirm = None    # app whose End button was pressed once
        self.ended = set()     # asked to quit; a second try is forced
        self.shown = []
        self.rows = []
        self.load = {}
        self.cpus = cpu_times()
        self.procs = processes()
        self.sampled = time.monotonic()
        self.groups = [(n, c) for n, c in (
            ("Performance cores", cpu_list("/sys/devices/cpu_core/cpus")),
            ("Efficiency cores", cpu_list("/sys/devices/cpu_atom/cpus"))) if c]
        if not self.groups:
            self.groups = [("Cores", sorted(c for c in self.cpus if c != "all"))]
        self.package = next((f.replace("_label", "_input")
                             for f in glob.glob("/sys/class/hwmon/hwmon*/temp*_label")
                             if sysfs(f).startswith(("Package", "Tctl"))), None)
        self.fans = next((sorted(glob.glob(h + "/fan*_input"))
                          for h in sorted(glob.glob("/sys/class/hwmon/hwmon*"))
                          if glob.glob(h + "/fan*_input")), [])
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        self.bus.signal_subscribe(PPD[0], "org.freedesktop.DBus.Properties", "PropertiesChanged",
                                  None, None, Gio.DBusSignalFlags.NONE, self.profile_changed)
        self.ppd = self.props(*PPD)
        self._refresh()
        GLib.timeout_add(400, lambda: (self._refresh(), False)[1])  # first real CPU reading
        GLib.timeout_add(2000, lambda: (self._refresh(), True)[1])

    def profile_changed(self, *_):
        self.ppd = self.props(*PPD)
        self.queue_refresh()

    # --- state ------------------------------------------------------------
    def read(self):
        now = time.monotonic()
        if now - self.sampled >= 0.3 or not self.data:
            cpus, procs = cpu_times(), processes()
            self.load = {}
            for c, (busy, total) in cpus.items():
                was = self.cpus.get(c, (busy, total))
                self.load[c] = max(busy - was[0], 0) / max(total - was[1], 1)
            ticks = max(cpus["all"][1] - self.cpus["all"][1], 1)
            self.apps = {}
            for pid, (name, uid, start, used, mem) in procs.items():
                old = self.procs.get(pid)
                spent = used - old[3] if old and old[2] == start else 0
                app = self.apps.setdefault(name, {"cpu": 0, "mem": 0, "pids": [], "mine": True})
                app["cpu"] += max(spent, 0) / ticks
                app["mem"] += mem
                app["pids"].append((pid, start))
                app["mine"] &= uid == ME
            self.cpus, self.procs, self.sampled = cpus, procs, now
        speeds = [number(f) for f in glob.glob(
            "/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")]
        return {
            "ghz": sum(speeds) / len(speeds) / 1e6 if speeds else 0,
            "temp": number(self.package) // 1000 if self.package else 0,
            "fans": [number(f) for f in self.fans],
            "mem": memory(),
            "profile": self.ppd.get("ActiveProfile"),
            "limits": [sysfs(PSTATE + "/no_turbo") == "0", number(PSTATE + "/max_perf_pct"),
                       number(SWAPPINESS)] if os.path.exists(PSTATE + "/no_turbo") else None,
        }

    def structure(self, d):
        return (d["profile"], d["limits"], self.more, self.sort,
                self.want and self.want[0])

    def values(self, d):
        return {"max": self.want[1], "swap": self.want[2]} if self.want else {}

    def update(self, d):
        super().update(d)
        self.cpu_text.set_text(f"{self.load['all'] * 100:.0f}%")
        hot = d["temp"] >= 95
        self.cpu_info.set_text(f"{d['ghz']:.1f} GHz  ·  {d['temp']}°C" + (" (very hot)" if hot else ""))
        ctx = self.cpu_info.get_style_context()
        (ctx.add_class if hot else ctx.remove_class)("error")
        for area in self.areas:
            area.queue_draw()
        parts = ["Load " + " ".join(f"{x:.1f}" for x in os.getloadavg())]
        if any(d["fans"]):
            parts.append("Fans " + " / ".join(str(f) for f in d["fans"]) + " rpm")
        self.cpu_more.set_text("  ·  ".join(parts))

        m = d["mem"]
        used = m["MemTotal"] - m["MemAvailable"]
        self.mem_text.set_text(f"{used * 100 / m['MemTotal']:.0f}%")
        self.mem_info.set_text(f"{size(used)} of {size(m['MemTotal'])}")
        self.mem_bar.set_fraction(used / m["MemTotal"])
        self.mem_more.set_text(f"{size(m['MemAvailable'])} available  ·  "
                               f"{size(m['Cached'] + m['Buffers'])} cache")
        if m["SwapTotal"]:
            swap = m["SwapTotal"] - m["SwapFree"]
            self.swap_info.set_text(f"{size(swap)} of {size(m['SwapTotal'])}")
            self.swap_bar.set_fraction(swap / m["SwapTotal"])
        with open("/proc/uptime") as f:
            self.uptime.set_text("Up " + duration(float(f.read().split()[0])))
        self.update_apps()

    def update_apps(self):
        if self.confirm and self.confirm not in self.apps:
            self.confirm = None
        self.ended &= set(self.apps)
        if not (self.shown and (self.hover or self.confirm)):
            self.shown = sorted(self.apps, key=lambda n: -self.apps[n][self.sort])[:ROWS]
        for i, (box, name, cpu, mem, end) in enumerate(self.rows):
            app = self.apps.get(self.shown[i]) if i < len(self.shown) else None
            box.set_opacity(1 if app else 0)  # keeps its space, so nothing jumps
            end.set_sensitive(bool(app) and app["mine"] and self.shown[i] not in PROTECTED)
            if not app:
                continue
            key, count = self.shown[i], len(app["pids"])
            name.set_text(key + (f" ({count})" if count > 1 else ""))
            cpu.set_text(f"{app['cpu'] * 100:.0f}%")
            mem.set_text(size(app["mem"]))
            asking = key == self.confirm
            end.get_child().set_text(
                ("Force?" if key in self.ended else "End?") if asking else
                "󰅖" if end.get_sensitive() else " ")
            ctx = end.get_style_context()
            (ctx.add_class if asking else ctx.remove_class)("danger")

    # --- layout -----------------------------------------------------------
    def heading(self, icon, name):
        """Icon and name, a big percentage, and details on the right."""
        box = Gtk.Box(spacing=8)
        box.set_margin_start(4)
        percent, info = label("", "title"), label("", "dim")
        box.pack_start(label(f"{icon}  {name}"), False, False, 0)
        box.pack_start(percent, False, False, 0)
        box.pack_end(info, False, False, 0)
        self.list.pack_start(box, False, False, 2)
        return percent, info

    def note(self):
        w = label("", "dim")
        w.set_margin_start(4)
        self.list.pack_start(w, False, False, 2)
        return w

    def bar(self):
        w = Gtk.ProgressBar()
        w.set_margin_start(4)
        self.list.pack_start(w, False, False, 4)
        return w

    def build(self, d):
        self.cpu_text, self.cpu_info = self.heading("\uf4bc", "CPU")
        cores = Gtk.Box(spacing=12, homogeneous=True)
        cores.set_margin_start(4)
        self.areas = []
        for name, cpus in self.groups:
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            area = Gtk.DrawingArea()
            area.set_size_request(-1, 40)
            area.connect("draw", self.draw_cores, cpus)
            self.areas.append(area)
            col.pack_start(area, False, False, 2)
            col.pack_start(label(name, "dim"), False, False, 0)
            cores.pack_start(col, True, True, 0)
        self.list.pack_start(cores, False, False, 2)
        self.cpu_more = self.note()
        self.list.pack_start(Gtk.Separator(), False, False, 0)

        self.mem_text, self.mem_info = self.heading("\uefc5", "Memory")
        self.mem_bar = self.bar()
        self.mem_more = self.note()
        if d["mem"]["SwapTotal"]:
            _, self.swap_info = self.heading("󰓡", "Swap")
            self.swap_bar = self.bar()
        self.list.pack_start(Gtk.Separator(), False, False, 0)

        self.build_apps()

        if self.ppd.get("Profiles"):
            self.section("Power mode")
            self.profile_buttons(self.ppd)
        if d["limits"]:
            self.list.pack_start(
                self.left(button("󰅃  Less" if self.more else "󰅀  Limits",
                                 lambda: self.set("more", not self.more))), False, False, 2)
            if self.more:
                self.build_limits(d)
        self.uptime = self.note()

    def build_apps(self):
        head = Gtk.Box()
        head.pack_start(label("Apps", "section", expand=True), True, True, 0)
        for key, text in (("cpu", "By CPU"), ("mem", "By memory")):
            style = ("active",) if self.sort == key else ()
            head.pack_start(button(text, lambda k=key: self.set("sort", k), *style),
                            False, False, 0)
        self.list.pack_start(head, False, False, 0)
        area = Gtk.EventBox()
        area.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        area.connect("enter-notify-event", self.pointer, True)
        area.connect("leave-notify-event", self.pointer, False)
        self.hover = False
        self.shown = []
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.rows = []
        for i in range(ROWS):
            line = Gtk.Box(spacing=6)
            name, cpu, mem = label("", expand=True), label("", "dim"), label("", "dim")
            name.set_margin_start(4)
            cpu.set_xalign(1)
            mem.set_xalign(1)
            cpu.set_width_chars(4)
            mem.set_width_chars(7)
            end = button("󰅖", lambda n=i: self.end(n), "small")
            end.set_size_request(64, -1)
            line.pack_start(name, True, True, 0)
            for w in (cpu, mem, end):
                line.pack_start(w, False, False, 0)
            box.pack_start(line, False, False, 0)
            self.rows.append((line, name, cpu, mem, end))
        area.add(box)
        self.list.pack_start(area, False, False, 0)

    def build_limits(self, d):
        if not self.want:
            self.want = list(d["limits"])
        self.section("Limits (reset when you restart)")
        turbo = self.want[0]
        self.row("󰄲" if turbo else "󰄱", "Turbo boost", "faster, but hotter",
                 lambda: self.edit(0, not self.want[0]), active=turbo)
        self.slider("max", "Max CPU speed", 20, 100, lambda v: self.edit(1, v))
        self.slider("swap", "Swappiness   ", 0, 200, lambda v: self.edit(2, v), unit="")
        self.apply_btn = button("Apply limits", self.apply, "active")
        self.apply_btn.set_halign(Gtk.Align.CENTER)
        self.apply_btn.set_sensitive(self.want != d["limits"])
        self.list.pack_start(self.apply_btn, False, False, 2)

    def draw_cores(self, area, cr, cpus):
        ctx = area.get_style_context()
        width, height = area.get_allocated_width(), area.get_allocated_height()
        step = width / len(cpus)
        for i, cpu in enumerate(cpus):
            load = min(self.load.get(cpu, 0), 1)
            for color, share in (("second-background", 1),
                                 ("urgent" if load > 0.9 else "color1", load)):
                Gdk.cairo_set_source_rgba(cr, ctx.lookup_color(color)[1])
                cr.rectangle(i * step, height * (1 - share), step - 3, height * share)
                cr.fill()

    # --- actions ----------------------------------------------------------
    def set(self, attr, value):
        setattr(self, attr, value)
        if attr == "more":
            self.want = None
        self.confirm = None
        self.queue_refresh()

    def pointer(self, _w, event, inside):
        if event.detail != Gdk.NotifyType.INFERIOR:  # not just moving onto a button in the list
            self.hover = inside
            if not inside:
                self.confirm = None
                self.update_apps()

    def end(self, index):
        name = self.shown[index]
        app = self.apps.get(name)
        if not app or not app["mine"] or name in PROTECTED:
            return
        if self.confirm != name:
            self.confirm = name
            self.update_apps()
            return
        force = name in self.ended
        for pid, start in app["pids"]:
            now = processes_start(pid)
            if now == start and pid != os.getpid():  # the number may have been reused
                try:
                    os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
                except OSError:
                    pass
        self.ended.add(name)
        self.confirm = None
        self.say(f"Force-closed {name}" if force else f"Asked {name} to close")
        GLib.timeout_add(700, lambda: (self.queue_refresh(), False)[1])
        self.update_apps()

    def edit(self, which, value):
        self.want[which] = value
        self.apply_btn.set_sensitive(self.want != self.data["limits"])
        if which == 0:
            self.queue_refresh()

    def apply(self):
        turbo, top, swap = wanted = list(self.want)

        def done(code, err):
            now = self.read()["limits"]
            if code == 126:
                self.say("Cancelled, nothing changed")
            elif code:
                self.say(err or "Could not change the limits", error=True)
            elif now != wanted:
                self.say("The system did not accept all of the limits", error=True)
            else:
                self.say("Limits applied")
            self.queue_refresh()

        self.as_root(APPLY, ("0" if turbo else "1", str(top), str(swap)), done)


def processes_start(pid):
    raw = sysfs(f"/proc/{pid}/stat")
    return raw[raw.rindex(")") + 2:].split()[19] if raw else None
