"""A strip of day cards with their calendar events, for the clock panel.

Seven are in view, with today first. The wheel, a touchpad, the arrow keys and the buttons
move through them. Hovering over a day with events shows them in full.
"""
from datetime import date, datetime, timedelta

from gi.repository import Gdk, GLib, Gtk, Pango

from traymenu import button, key_hints, label

BACK, AHEAD = 90, 180  # how many days there are
IN_VIEW, WIDTH, HEIGHT, GAP = 7, 118, 166, 6
STEP = WIDTH + GAP
LINES = {1: 6, 2: 3, 3: 2}  # events on a card: lines for each, with its time


def by_day(events):
    """{date: its events}. One that lasts several days is in each of them."""
    days = {}
    for e in events:
        day = date.fromtimestamp(e["start"])
        last = date.fromtimestamp(max(e["end"] - 1, e["start"]))
        while day <= last:
            days.setdefault(day, []).append(e)
            day += timedelta(days=1)
    for day in days.values():
        day.sort(key=lambda e: (not e["whole_day"], e["start"]))
    return days


class DayCards(Gtk.Box):
    def __init__(self, clock_text, open_app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.clock_text, self.open_app = clock_text, open_app
        self.shown = None  # the events on the cards
        self.goal = BACK * STEP  # where the strip is, or is moving to
        self.moving = self.settling = 0
        self.first = date.today() - timedelta(days=BACK)

        head = Gtk.Box()
        self.month = label("", "title")
        self.status = label("", "dim")
        self.connect_google = button("Connect Google Calendar", lambda: self.open_app(
            ["env", "XDG_CURRENT_DESKTOP=GNOME", "gnome-control-center", "online-accounts"]), "small")
        self.connect_google.set_no_show_all(True)
        self.connect_google.get_child().show()
        head.pack_start(self.month, False, False, 4)
        head.pack_start(self.status, False, False, 12)
        for w in (button("Open calendar", lambda: self.open_app(["gnome-calendar"]), "small"),
                  self.connect_google,
                  button("\U000f0142", lambda: self.move(IN_VIEW), "small"),
                  button("Today", self.today, "small"),
                  button("\U000f0141", lambda: self.move(-IN_VIEW), "small")):
            head.pack_end(w, False, False, 0)
        keys = key_hints(("← →", "day"), ("Home", "today"))
        keys.set_margin_top(0)
        head.pack_end(keys, False, False, 10)
        self.pack_start(head, False, False, 2)

        self.strip = Gtk.Box(spacing=GAP)
        self.scroll = Gtk.ScrolledWindow(halign=Gtk.Align.CENTER)
        self.scroll.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.EXTERNAL)  # no scrollbars
        self.scroll.set_size_request(IN_VIEW * STEP - GAP, HEIGHT)
        self.scroll.add(self.strip)
        self.scroll.connect("scroll-event", self.on_scroll)
        self.place = self.scroll.get_hadjustment()
        self.place.connect("changed", lambda *_: self.moving or self.place.set_value(self.goal))
        self.place.connect("value-changed", lambda *_: self.name_month())
        self.pack_start(self.scroll, True, True, 0)

    # --- moving -----------------------------------------------------------
    def go(self, goal):
        """Glide there."""
        self.goal = min(max(goal, 0), (BACK + AHEAD + 1 - IN_VIEW) * STEP)
        if not self.moving:
            self.moving = self.add_tick_callback(self.glide)

    def glide(self, *_):
        left = self.goal - self.place.get_value()
        if abs(left) < 1:
            self.moving = 0
            self.place.set_value(self.goal)
            return False
        self.place.set_value(self.place.get_value() + left * 0.25)
        return True

    def move(self, days):
        self.go((round(self.goal / STEP) + days) * STEP)

    def today(self):
        self.go(BACK * STEP)

    def on_scroll(self, _w, event):
        smooth, dx, dy = event.get_scroll_deltas()
        if not smooth:
            back = event.direction in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.LEFT)
            dx, dy = (-1 if back else 1), 0
        self.go(self.goal + (dx + dy) * STEP)
        # A touchpad stops anywhere, so line the cards up afterwards.
        if self.settling:
            GLib.source_remove(self.settling)
        self.settling = GLib.timeout_add(180, self.settle)
        return True

    def settle(self):
        self.settling = 0
        self.move(0)
        return False

    def name_month(self):
        i = round(self.place.get_value() / STEP)
        a, b = (self.first + timedelta(days=i + n) for n in (0, IN_VIEW - 1))
        text = b.strftime("%B %Y")
        if a.month != b.month:
            text = a.strftime("%b %Y – " if a.year != b.year else "%b – ") + b.strftime("%b %Y")
        self.month.set_text("\U000f00f0  " + text)

    # --- the cards --------------------------------------------------------
    def show(self, data, loading=False):
        """data is what events.py prints, or None if there is nothing to show."""
        self.status.set_text("" if data else "Loading events…" if loading else "Could not read the calendars")
        self.connect_google.set_visible(bool(data) and not data["online"])
        events = data["events"] if data else []
        if events == self.shown:
            return
        self.shown = events
        for c in self.strip.get_children():
            c.destroy()
        days, today = by_day(events), date.today()
        for n in range(BACK + AHEAD + 1):
            day = self.first + timedelta(days=n)
            self.strip.pack_start(self.card(day, today, days.get(day, [])), False, False, 0)
        self.strip.show_all()
        self.name_month()

    def card(self, day, today, events):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        card.set_size_request(WIDTH, HEIGHT)
        style = card.get_style_context()
        style.add_class("daycard")
        if day == today:
            style.add_class("now")
        elif day < today:
            style.add_class("past")
        head = Gtk.Box()
        head.pack_start(label("Today" if day == today else day.strftime("%a"), "weekname", expand=True), True, True, 0)
        head.pack_end(label(str(day.day), "number"), False, False, 0)
        card.pack_start(head, False, False, 0)
        shown = events[:3]
        for e in shown:
            lines = LINES[len(shown)]
            if not e["whole_day"]:
                start = datetime.fromtimestamp(e["start"])
                time = label(self.clock_text(start) if start.date() == day else "continues", "when")
                card.pack_start(time, False, False, 0)
                lines -= 1
            title = label(e["title"], "event")
            title.set_line_wrap(True)
            title.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            title.set_lines(lines)
            title.set_max_width_chars(1)  # as wide as the card, not as its text
            card.pack_start(title, False, False, 0)
            title.set_margin_bottom(3)
        if len(events) > len(shown):
            card.pack_start(label(f"+{len(events) - len(shown)} more", "when"), False, False, 0)
        if events:
            card.set_tooltip_text("\n".join([day.strftime("%A, %-d %B")] + [self.full(e) for e in events]))
        return card

    def full(self, e):
        if e["whole_day"]:
            return "All day  " + e["title"]
        start, end = (self.clock_text(datetime.fromtimestamp(e[k])) for k in ("start", "end"))
        return f"{start} – {end}  {e['title']}"
