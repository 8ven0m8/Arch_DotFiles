"""Weather and coming events, below the daylight map in the clock panel.

The weather comes from open-meteo.com for the city of the time zone; nothing else is sent.
It is kept for half an hour, and shown from there when there is no connection.
"""
import json
import os
import subprocess
import threading
import time
from datetime import date

from gi.repository import GLib, Gtk, Pango

from traymenu import label
from traymenu_days import AHEAD, BACK, DayCards

CACHE = os.path.expanduser("~/.cache/waybar-weather.json")
EVENTS_CACHE = os.path.expanduser("~/.cache/waybar-events.json")
EVENTS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "events.py")
FRESH = 1800
URL = ("https://api.open-meteo.com/v1/forecast?latitude={:.2f}&longitude={:.2f}&timezone=auto&forecast_days=6"
       "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,relative_humidity_2m,is_day"
       "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max")
KINDS = (  # highest code of the kind, icon, name
    (0, "\U000f0599", "Clear"), (2, "\U000f0595", "Partly cloudy"), (3, "\U000f0590", "Cloudy"),
    (48, "\U000f0591", "Fog"), (57, "\U000f0597", "Drizzle"), (65, "\U000f0597", "Rain"),
    (67, "\U000f067f", "Freezing rain"), (77, "\U000f0598", "Snow"), (82, "\U000f0596", "Showers"),
    (86, "\U000f0f36", "Snow showers"), (99, "\U000f0593", "Thunderstorm"))
MOON = "\U000f0594"


def kind(code, night=False):
    icon, name = next(((i, n) for top, i, n in KINDS if code <= top), KINDS[2][1:])
    return (MOON if night and code <= 2 else icon), name


def cached(place):
    try:
        with open(CACHE, encoding="utf-8") as f:
            data = json.load(f)
        return data if data["place"] == list(place) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def fetch(place):
    import urllib.request  # slow to load, and mostly the cache is enough
    with urllib.request.urlopen(URL.format(*place), timeout=10) as r:
        got = json.load(r)
    data = {"place": list(place), "at": time.time(), "current": got["current"], "daily": got["daily"]}
    with open(CACHE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(CACHE + ".tmp", CACHE)
    return data


class WeatherEvents(Gtk.Box):
    def __init__(self, clock_text, open_app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.clock_text, self.open_app = clock_text, open_app
        self.place = None
        self.weather, self.days = Gtk.Box(spacing=12), DayCards(clock_text, open_app)
        for box in (self.weather, self.days):
            self.pack_start(Gtk.Separator(), False, False, 0)
            self.pack_start(box, box is self.days, True, 0)
        # The full height from the start, because the card can't grow while it slides.
        self.weather.set_size_request(-1, 84)
        self.message(self.weather, "Loading the weather…")
        self.days.show(self.last_events(), loading=True)
        threading.Thread(target=self.load_events, daemon=True).start()

    @staticmethod
    def clear(box):
        for c in box.get_children():
            c.destroy()

    def message(self, box, text):
        self.clear(box)
        box.pack_start(label(text, "section"), False, False, 0)
        box.show_all()

    # --- weather ----------------------------------------------------------
    def set_place(self, name, lat, lon):
        if self.place == (name, lat, lon):
            return
        self.place = (name, lat, lon)
        self.load_weather()

    def load_weather(self):
        """From the cache at once, and from the internet if that is old. True, for a timer."""
        if not self.place:
            return True
        place = tuple(round(v, 2) for v in self.place[1:])
        old = cached(place)
        if old:
            self.show_weather(old)
        if old and time.time() - old["at"] < FRESH:
            return True

        def job():
            time.sleep(0.6)  # not while the panel is sliding in
            try:
                data = fetch(place)
            except (OSError, ValueError, KeyError):
                if not old:
                    GLib.idle_add(lambda: self.message(self.weather, "No weather: is the internet working?"))
                return
            GLib.idle_add(lambda: self.show_weather(data))
        threading.Thread(target=job, daemon=True).start()
        return True

    def show_weather(self, data):
        now, days = data["current"], data["daily"]
        self.clear(self.weather)
        icon, name = kind(now["weather_code"], not now["is_day"])
        sign = label(icon, "big")
        sign.set_margin_start(6)
        sign.set_margin_end(4)
        sign.set_ellipsize(Pango.EllipsizeMode.NONE)
        self.weather.pack_start(sign, False, False, 0)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        age = round((time.time() - data["at"]) / 3600)
        old = f"  ·  {age} h ago" if time.time() - data["at"] > 2 * FRESH else ""
        for text, style in ((f"{now['temperature_2m']:.0f}°  {name}", "title"),
                            (f"{self.place[0]}  ·  feels like {now['apparent_temperature']:.0f}°{old}", "dim"),
                            (f"Wind {now['wind_speed_10m']:.0f} km/h  ·  Humidity {now['relative_humidity_2m']}%", "dim")):
            texts.pack_start(label(text, style), False, False, 1)
        self.weather.pack_start(texts, True, True, 0)
        shown = 0
        for i, day in enumerate(days["time"]):
            day = date.fromisoformat(day)
            if day <= date.fromisoformat(now["time"][:10]) and i == 0:
                title = "Today"
            elif shown < 5:
                title = day.strftime("%a")
            if shown == 5:
                break
            shown += 1
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
            column.set_size_request(74, -1)
            rain = days["precipitation_probability_max"][i] or 0
            for text, style in ((title, "dim"), (kind(days["weather_code"][i])[0], "song"),
                                (f"{days['temperature_2m_max'][i]:.0f}° / {days['temperature_2m_min'][i]:.0f}°", ""),
                                (f"\U000f058c {rain}%", "dim")):
                w = Gtk.Label(label=text)
                if style:
                    w.get_style_context().add_class(style)
                column.pack_start(w, False, False, 0)
            self.weather.pack_start(column, False, False, 0)
        self.weather.show_all()

    # --- events -----------------------------------------------------------
    @staticmethod
    def last_events():
        """What was read last time, or None."""
        try:
            with open(EVENTS_CACHE, encoding="utf-8") as f:
                data = json.load(f)
            return data if all("end" in e for e in data["events"]) and "online" in data else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def load_events(self):
        try:
            out = subprocess.run([EVENTS, str(BACK), str(AHEAD)], capture_output=True, text=True, timeout=30, check=True).stdout
            data = json.loads(out)
        except (OSError, ValueError, subprocess.SubprocessError):
            data = self.last_events()
        else:
            try:
                with open(EVENTS_CACHE + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(data, f)
                os.chmod(EVENTS_CACHE + ".tmp", 0o600)
                os.replace(EVENTS_CACHE + ".tmp", EVENTS_CACHE)
            except OSError:
                pass  # it is only for a quicker start
        GLib.idle_add(lambda: self.show_events(data))

    def show_events(self, data):
        self.days.show(data)
