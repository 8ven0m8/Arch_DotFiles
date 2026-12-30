"""Clock panel for traymenu.py: world clocks, time zone and system time."""
import calendar
import json
import os
import subprocess
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from gi.repository import Gdk, Gio, GLib, Gtk

import clock_format
from traymenu import BAR, SLIDE_MS, LivePanel, button, label
from traymenu_sunmap import SunMapCard

SAVED = os.path.expanduser("~/.config/waybar/worldclocks.json")
YEARS = (1900, 2199)  # range of the calendar
CLOCK_24 = clock_format.is_24()  # follows the clock in the bar
MAP_SLIDE_MS = 240  # longer than the panel's, because the map is much wider
DEFAULTS = ["Asia/Kolkata", "Europe/London", "America/New_York", "Asia/Tokyo", "Australia/Sydney"]
TIMEDATE = ("org.freedesktop.timedate1", "/org/freedesktop/timedate1", "org.freedesktop.timedate1")
RENAME = {"GB": "United Kingdom", "KR": "South Korea", "KP": "North Korea"}
ALIASES = {"GB": "uk britain england scotland wales", "US": "usa america", "AE": "uae dubai",
           "IN": "delhi mumbai bangalore bengaluru chennai", "CN": "beijing",
           "NL": "holland", "CZ": "czechia"}


def coordinates(text):
    """'+2743+08519' (degrees and minutes, maybe seconds) as (27.72, 85.32)."""
    split = max(text.rfind("+"), text.rfind("-"))
    result = []
    for part, digits in ((text[:split], 2), (text[split:], 3)):
        n = part[1:]
        value = int(n[:digits]) + int(n[digits:digits + 2]) / 60 + int(n[digits + 2:] or 0) / 3600
        result.append(-value if part[0] == "-" else value)
    return tuple(result)


def load_places():
    """[(country, city, zone, search text, coordinates)] from the system time zone tables."""
    countries, places = {}, []
    with open("/usr/share/zoneinfo/iso3166.tab", encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#"):
                code, name = line.rstrip("\n").split("\t")
                countries[code] = RENAME.get(code, name)
    with open("/usr/share/zoneinfo/zone.tab", encoding="utf-8") as f:
        for line in f:
            if line.startswith("#"):
                continue
            code, coords, zone = line.rstrip("\n").split("\t")[:3]
            country, city = countries[code], zone.split("/")[-1].replace("_", " ")
            places.append((country, city, zone,
                           f"{country} {city} {zone} {ALIASES.get(code, '')}".lower(),
                           coordinates(coords)))
    return sorted(places)


def load_clocks():
    try:
        with open(SAVED, encoding="utf-8") as f:
            zones = json.load(f)
        for z in zones:
            ZoneInfo(z)
        if len(zones) == len(DEFAULTS):
            return zones
    except (OSError, ValueError, TypeError, KeyError):  # missing, corrupt or unknown zone
        pass
    return list(DEFAULTS)


def clock_text(t, seconds=False):
    if CLOCK_24:
        return t.strftime("%H:%M:%S" if seconds else "%H:%M")
    return t.strftime("%I:%M:%S %p" if seconds else "%I:%M %p").lstrip("0")


def difference(there, here):
    minutes = round((there.utcoffset() - here.utcoffset()).total_seconds() / 60)
    if not minutes:
        text = "same time"
    else:
        h, m = divmod(abs(minutes), 60)
        size = " ".join(p for p in (f"{h}h" if h else "", f"{m}m" if m else "") if p)
        text = f"{size} {'ahead' if minutes > 0 else 'behind'}"
    days = (there.date() - here.date()).days
    return text + {1: ", tomorrow", -1: ", yesterday"}.get(days, "")


def parse_time(date, time):
    """Accepts 24-hour or AM/PM times. Returns a naive datetime or None."""
    time = time.strip().upper().replace(".", ":")
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p"):
        try:
            return datetime.strptime(f"{date.strip()} {time}", "%Y-%m-%d " + fmt)
        except ValueError:
            continue
    return None


class ClockPanel(LivePanel):
    title = "󰥔  Clock"
    has_scan = False
    has_switch = False
    footer = None
    max_height = 820  # tall enough to show the calendar without scrolling

    def __init__(self):
        super().__init__()
        self.places = load_places()
        self.names = {zone: (country, city) for country, city, zone, *_ in self.places}
        self.coords = {p[2]: p[4] for p in self.places}
        self.clocks = load_clocks()
        self.month = None  # (year, month) on show in the calendar; None follows today
        self.today = None
        self.view = "days"  # or the "months" / "years" selector
        self.page = 0  # first year in the year selector
        self.grid_height = -1
        self.picking = None  # index of the clock being changed, or "local"
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        self.system = self.load_system()
        self.bus.signal_subscribe(TIMEDATE[0], "org.freedesktop.DBus.Properties",
                                  "PropertiesChanged", TIMEDATE[1], None,
                                  Gio.DBusSignalFlags.NONE, self.system_changed)
        self.add_map()
        self._refresh()
        GLib.timeout_add(500, lambda: (self.update(self.data), True)[1])

    # --- the daylight map, left of the panel --------------------------------
    def add_map(self):
        self.sunmap = SunMapCard(clock_text, self.open_app)
        self.map_revealer = Gtk.Revealer()  # as tall as the panel beside it
        after = BAR == "left"  # then the map is on the other side of the panel
        self.map_revealer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_RIGHT if after else Gtk.RevealerTransitionType.SLIDE_LEFT)
        self.map_revealer.set_transition_duration(MAP_SLIDE_MS)
        self.map_revealer.add(self.sunmap)
        # Side by side, so the map slides out from the panel's edge.
        self.remove(self.revealer)
        both = Gtk.Box(halign=self.revealer.get_halign(), valign=self.revealer.get_valign())
        for w in (self.revealer, self.map_revealer) if after else (self.map_revealer, self.revealer):
            both.pack_start(w, False, False, 0)
        card = self.revealer.get_child().get_child()
        (card.set_margin_end if after else card.set_margin_start)(6)
        self.add(both)
        self.connect("map", lambda *_: self.sunmap.map.prepare(self.get_window()))
        self.revealer.connect("notify::child-revealed", self.show_map)

    def open_app(self, command):
        self.settings_cmd = command
        self.open_settings()

    def show_map(self, *_):
        """Like the music card: wait until the panel is down, then come out from its side."""
        if not self.closing:
            self.map_revealer.set_reveal_child(True)

    def close_panel(self, *_):
        self.map_revealer.set_transition_duration(SLIDE_MS)  # leave together with the panel
        self.map_revealer.set_reveal_child(False)
        return super().close_panel()

    def show_places(self, d):
        def place(zone):
            return (self.name(zone)[1], *self.coords[zone]) if zone in self.coords else None
        self.sunmap.set_places(place(d["zone"]), [p for p in map(place, d["clocks"]) if p],
                               ZoneInfo(d["zone"]))

    # --- state ------------------------------------------------------------
    def load_system(self):
        try:
            return self.bus.call_sync(
                TIMEDATE[0], TIMEDATE[1], "org.freedesktop.DBus.Properties", "GetAll",
                GLib.Variant("(s)", (TIMEDATE[2],)), None, Gio.DBusCallFlags.NONE, 3000, None
            ).unpack()[0]
        except GLib.Error:
            return {}

    def system_changed(self, *_):
        self.system = self.load_system()
        self.queue_refresh()

    def read(self):
        return {"zone": self.system.get("Timezone") or "UTC", "auto": self.system.get("NTP", False),
                "clocks": list(self.clocks), "picking": self.picking}

    def structure(self, d):
        return (d["zone"], d["auto"], d["clocks"], d["picking"])

    def values(self, d):
        return {}

    def update(self, d):
        if d["picking"] is not None:
            return
        now = datetime.now(timezone.utc)
        here = now.astimezone(ZoneInfo(d["zone"]))
        self.big.set_text(clock_text(here, seconds=True))
        self.date.set_text(here.strftime("%A, %-d %B %Y"))
        if here.date() != self.today:
            self.today = here.date()
            self.fill_calendar()
        for zone, (time, detail) in zip(d["clocks"], self.rows):
            there = now.astimezone(ZoneInfo(zone))
            time.set_text(clock_text(there))
            detail.set_text(f"{self.name(zone)[1]}  ·  {difference(there, here)}")

    def name(self, zone):
        return self.names.get(zone, (zone, zone.split("/")[-1].replace("_", " ")))

    # --- layout -----------------------------------------------------------
    def build(self, d):
        if d["picking"] is not None:
            self.build_picker(d["picking"])
            return
        self.show_places(d)
        self.big, self.date = label("", "big"), label("", "dim")
        for w in (self.big, self.date):
            w.set_margin_start(4)
            self.list.pack_start(w, False, False, 0)

        self.section("World clocks (click one to change it)")
        self.rows = [self.clock_row(i, zone) for i, zone in enumerate(d["clocks"])]

        self.section("My time")
        self.row("󰍎", "Time zone", self.name(d["zone"])[1], lambda: self.pick("local"))
        self.row("󰄲" if d["auto"] else "󰄱", "Set time automatically", "",
                 lambda: self.change("SetNTP", "(bb)", not d["auto"], True), active=d["auto"])
        if not d["auto"]:
            self.manual_form(d)

        self.list.pack_start(Gtk.Separator(), False, False, 0)
        self.calendar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.list.pack_start(self.calendar, False, False, 0)
        self.today = datetime.now(ZoneInfo(d["zone"])).date()
        self.fill_calendar()

    def shown(self):
        return self.month or (self.today.year, self.today.month)

    def show_month(self, year, month):
        """Show a month, given as any month count: month 13 is next January."""
        count = min(max(year * 12 + month - 1, YEARS[0] * 12), YEARS[1] * 12 + 11)
        picked = (count // 12, count % 12 + 1)
        self.month = None if picked == (self.today.year, self.today.month) else picked

    def turn(self, step):
        """The arrows: a month, a year or a page of years, depending on the view."""
        year, month = self.shown()
        if self.view == "years":
            self.page = min(max(self.page + step * 12, YEARS[0]), YEARS[1] - 11)
        elif self.view == "months":
            self.show_month(year + step, month)
        else:
            self.show_month(year, month + step)
        self.fill_calendar()

    def open_view(self, view):
        """Open the month or year selector; clicking the same title again closes it."""
        self.view = "days" if view == self.view else view
        year = self.shown()[0]
        self.page = min(max(year - year % 12, YEARS[0]), YEARS[1] - 11)
        self.fill_calendar()

    def select(self, year, month):
        self.view = "days"
        self.show_month(year, month)
        self.fill_calendar()

    def fill_calendar(self):
        self.clear(self.calendar)
        year, month = self.shown()
        head = Gtk.Box()
        head.pack_start(button("󰅁", lambda: self.turn(-1)), False, False, 0)
        titles = Gtk.Box(halign=Gtk.Align.CENTER)
        for view, text in (("months", date(year, month, 1).strftime("%B")), ("years", str(year))):
            style = ("month", "open") if view == self.view else ("month",)
            titles.pack_start(button(text, lambda v=view: self.open_view(v), *style),
                              False, False, 0)
        head.pack_start(titles, True, True, 0)
        head.pack_end(button("󰅂", lambda: self.turn(1)), False, False, 0)
        if self.month or self.view != "days":
            head.pack_end(button("Today", lambda: self.select(self.today.year, self.today.month)),
                          False, False, 0)
        self.calendar.pack_start(head, False, False, 0)

        if self.view == "days":
            body = self.day_grid(year, month)
        elif self.view == "months":
            body = self.choice_grid(
                [(date(year, m, 1).strftime("%b"), (year, m)) for m in range(1, 13)],
                (year, month), (self.today.year, self.today.month))
        else:
            body = self.choice_grid(
                [(str(y), (y, month)) for y in range(self.page, self.page + 12)],
                (year, month), (self.today.year, month))
        self.calendar.pack_start(body, False, False, 2)
        self.calendar.show_all()
        # The selectors take the day grid's height, so the panel keeps its size.
        if self.view == "days":
            self.grid_height = body.get_preferred_height()[1]
        else:
            body.set_size_request(-1, self.grid_height)

    def choice_grid(self, choices, shown, current):
        grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True)
        for i, (text, target) in enumerate(choices):
            style = "today" if target == current else "shown" if target == shown else "choice"
            b = button(text, lambda t=target: self.select(*t), style)
            b.set_vexpand(True)
            grid.attach(b, i % 3, i // 3, 1, 1)
        return grid

    def day_grid(self, year, month):
        grid = Gtk.Grid(column_homogeneous=True, row_spacing=2)
        for col, name in enumerate(("Su", "Mo", "Tu", "We", "Th", "Fr", "Sa")):
            grid.attach(self.cell(name, "weekday"), col, 0, 1, 1)
        days = list(calendar.Calendar(calendar.SUNDAY).itermonthdates(year, month))
        # Always six weeks, so the panel doesn't change height between months.
        while len(days) < 42:
            days.append(date.fromordinal(days[-1].toordinal() + 1))
        for i, day in enumerate(days):
            if day.month != month:
                style = "outside"
            elif day == self.today:
                style = "today"
            else:
                style = "saturday" if i % 7 == 6 else "day"
            grid.attach(self.cell(str(day.day), "day", style), i % 7, i // 7 + 1, 1, 1)
        return grid

    @staticmethod
    def cell(text, *classes):
        w = Gtk.Label(label=text)
        for name in classes:
            w.get_style_context().add_class(name)
        return w

    def clock_row(self, index, zone):
        b = Gtk.Button()
        box = Gtk.Box(spacing=8)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        detail, time = label("", "dim"), label("")
        names.pack_start(label(self.name(zone)[0]), False, False, 0)
        names.pack_start(detail, False, False, 0)
        box.pack_start(names, True, True, 0)
        box.pack_end(time, False, False, 0)
        b.add(box)
        b.connect("clicked", lambda *_: self.pick(index))
        self.list.pack_start(b, False, False, 0)
        return time, detail

    def manual_form(self, d):
        here = datetime.now(ZoneInfo(d["zone"]))
        date = Gtk.Entry(text=here.strftime("%Y-%m-%d"), width_chars=11)
        time = Gtk.Entry(text=clock_text(here), width_chars=9)

        def submit(*_):
            t = parse_time(date.get_text(), time.get_text())
            if not t:
                self.say("Use a date like 2026-12-28 and a time like 3:45 PM or 15:45", error=True)
                return
            usec = int(t.replace(tzinfo=ZoneInfo(d["zone"])).timestamp()) * 1_000_000
            self.change("SetTime", "(xbb)", usec, False, True)

        box = Gtk.Box(spacing=4)
        for entry in (date, time):
            entry.connect("activate", submit)
            box.pack_start(entry, True, True, 0)
        box.pack_start(button("Set", submit, "active"), False, False, 0)
        self.list.pack_start(box, False, False, 4)

    def build_picker(self, target):
        self.section("Choose your time zone" if target == "local" else "Choose a country or city")
        entry = Gtk.Entry(placeholder_text="Search, e.g. Japan or Paris")
        results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        def search(*_):
            self.clear(results)
            words = entry.get_text().lower().split()
            found = [p for p in self.places if all(w in p[3] for w in words)]
            # "uk" should offer the UK before Kyiv: whole words first, then word starts.
            def rank(p):
                parts = p[3].replace("/", " ").split()
                return (not all(w in parts for w in words),
                        not all(any(x.startswith(w) for x in parts) for w in words))
            found.sort(key=rank)
            for country, city, zone, *_ in found[:8]:
                b = Gtk.Button()
                line = Gtk.Box(spacing=8)
                line.pack_start(label(country, expand=True), True, True, 0)
                line.pack_end(label(city, "dim"), False, False, 0)
                b.add(line)
                b.connect("clicked", lambda _b, z=zone: self.choose(z))
                results.pack_start(b, False, False, 0)
            if not found:
                results.pack_start(label("Nothing found", "section"), False, False, 0)
            self.matches = [p[2] for p in found]
            results.show_all()

        entry.connect("changed", search)
        entry.connect("activate", lambda *_: self.matches and self.choose(self.matches[0]))
        self.list.pack_start(entry, False, False, 4)
        self.list.pack_start(results, False, False, 0)
        self.list.pack_start(self.left(button("󰁍  Back", lambda: self.pick(None))), False, False, 4)
        search()
        GLib.idle_add(lambda: (entry.grab_focus(), False)[1])

    # --- actions ----------------------------------------------------------
    def pick(self, target):
        self.picking = target
        self.say("")
        self.queue_refresh()

    def choose(self, zone):
        target, self.picking = self.picking, None
        if target == "local":
            if zone != self.system.get("Timezone"):
                self.change("SetTimezone", "(sb)", zone, True)
        else:
            self.clocks[target] = zone
            try:
                with open(SAVED + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(self.clocks, f, indent=2)
                os.replace(SAVED + ".tmp", SAVED)
            except OSError as e:
                self.say(f"Could not save: {e}", error=True)
        self.queue_refresh()

    def change(self, method, signature, *args):
        """Ask systemd to change the clock. It shows its own password prompt, and
        this panel holds the keyboard, so step aside until that is answered."""
        def done(bus, res):
            self.show()
            try:
                bus.call_finish(res)
                self.say("")
                if method == "SetTimezone":
                    subprocess.run(["pkill", "-USR2", "-x", "waybar"], check=False)
            except GLib.Error as e:
                name = Gio.DBusError.get_remote_error(e) or ""
                if "InteractiveAuthorizationRequired" in name or "AccessDenied" in name:
                    self.say("Cancelled, nothing changed")
                else:
                    Gio.DBusError.strip_remote_error(e)
                    self.say(e.message, error=True)
            self.system_changed()

        self.hide()
        self.bus.call(*TIMEDATE, method, GLib.Variant(signature, args), None,
                      Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION, 120000, None, done)

    def on_key(self, w, event):
        if event.keyval == 0xFF1B and self.picking is not None:  # Escape
            self.pick(None)
            return True
        if event.keyval == 0xFF1B and self.view != "days":
            self.open_view(self.view)
            return True
        days = self.sunmap.below.days
        moves = {Gdk.KEY_Left: -1, Gdk.KEY_Right: 1, Gdk.KEY_Page_Up: -7, Gdk.KEY_Page_Down: 7}
        if not isinstance(self.get_focus(), Gtk.Entry):
            if event.keyval in moves:
                days.move(moves[event.keyval])
                return True
            if event.keyval == Gdk.KEY_Home:
                days.today()
                return True
        return super().on_key(w, event)
