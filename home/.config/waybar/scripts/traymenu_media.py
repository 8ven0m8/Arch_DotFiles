"""Media card shown to the left of the swaync notification panel.

Started by `traymenu.py notifications`. It follows swaync: it appears when the
panel is open and something can be played, and leaves when the panel closes.
"""
import base64
import json
import os
import subprocess
import threading
import urllib.parse
import urllib.request

import gi

gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, GtkLayerShell, Pango, PangoCairo  # noqa: E402

from traymenu import SLIDE_MS, button, die_with_parent, label  # noqa: E402
from traymenu_vinyl import Turntable  # noqa: E402

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
SWAYNC_CONFIG = os.path.expanduser("~/.config/swaync/config.json")
ART = 112
GAP = 6  # between the card and the notification panel
WIDTH = 384  # swaync draws its 380px panel with the border outside
MAX_ART_BYTES = 8_000_000
SHUFFLE, PREVIOUS, PLAY, PAUSE, NEXT, REPEAT, REPEAT_ONE = (
    "\U000f049f", "\U000f04ae", "\U000f040a", "\U000f03e4", "\U000f04ad", "\U000f0456",
    "\U000f0458")
BACK_10, FORWARD_10, VOLUME, MUTED = "\U000f0d2a", "\U000f0d71", "\U000f057e", "\U000f075f"


def clock(usec):
    s = max(int(usec // 1_000_000), 0)
    h, m, s = s // 3600, s // 60 % 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def panel_size():
    """(width with its border, height, side margin, margin to the bar) of swaync's panel, and
    whether it is on the left and at the bottom."""
    try:
        with open(SWAYNC_CONFIG, encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        c = {}
    left, low = c.get("control-center-positionX") == "left", c.get("control-center-positionY") == "bottom"
    return (c.get("control-center-width", 380) + 4, c.get("control-center-height", 620),
            c.get("control-center-margin-left" if left else "control-center-margin-right", 10),
            c.get("control-center-margin-bottom" if low else "control-center-margin-top", 4), left, low)


def load_art(url):
    """Album art as a pixbuf. Runs in a thread, because it may be a download."""
    parts = urllib.parse.urlparse(url)
    if parts.scheme == "data":
        data = base64.b64decode(url.split(",", 1)[1])
    elif parts.scheme in ("file", "http", "https"):
        with urllib.request.urlopen(url, timeout=6) as r:
            data = r.read(MAX_ART_BYTES)
    else:
        return None
    loader = GdkPixbuf.PixbufLoader()
    try:
        loader.write(data)
    finally:
        loader.close()
    return loader.get_pixbuf()


def cover(pixbuf, width, height):
    """Scale and crop to fill width x height."""
    w, h = pixbuf.get_width(), pixbuf.get_height()
    k = max(width / w, height / h)
    w, h = max(round(w * k), width), max(round(h * k), height)
    big = pixbuf.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
    return big.new_subpixbuf((w - width) // 2, (h - height) // 2, width, height)


class MediaCard(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.chosen = None     # bus name picked with the player button
        self.name = None       # bus name on show
        self.state = {}
        self.length = 0
        self.art_url = None
        self.art = self.backdrop = None
        self.big = None         # the backdrop at the card's size: the record redraws it 15 times a second
        self.stream = None      # this player's sound stream: (index, channels, muted)
        self.dragging = False
        self.updating = False
        self.pending = 0
        self.closing = False
        self.seen_open = False

        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "waybar-media")
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)  # above swaync's click catcher
        width, self.full_height, margin, self.gap, self.left, self.low = panel_size()
        edge = GtkLayerShell.Edge.LEFT if self.left else GtkLayerShell.Edge.RIGHT
        GtkLayerShell.set_anchor(self, GtkLayerShell.Edge.BOTTOM if self.low else GtkLayerShell.Edge.TOP, True)
        GtkLayerShell.set_anchor(self, edge, True)
        GtkLayerShell.set_margin(self, edge, margin + width)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)

        # The window ends at the panel's edge and keeps its full size; the card slides
        # inside it, so it seems to come out from behind the panel.
        self.room = Gtk.Box()
        self.add(self.room)
        self.revealer = Gtk.Revealer(halign=Gtk.Align.START if self.left else Gtk.Align.END,
                                     valign=Gtk.Align.END if self.low else Gtk.Align.START)
        self.revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_RIGHT if self.left
                                          else Gtk.RevealerTransitionType.SLIDE_LEFT)
        self.revealer.set_transition_duration(SLIDE_MS)
        (self.room.pack_start if self.left else self.room.pack_end)(self.revealer, False, False, 0)
        self.connect("map", lambda *_: self.revealer.set_reveal_child(True))
        self.build()

        self.bus.signal_subscribe(None, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                                  PATH, None, Gio.DBusSignalFlags.NONE, self.queue_refresh)
        self.bus.signal_subscribe(None, PLAYER, "Seeked", PATH, None,
                                  Gio.DBusSignalFlags.NONE, self.queue_refresh)
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus",
                                  "NameOwnerChanged", None, None,
                                  Gio.DBusSignalFlags.NONE, self.owner_changed)
        self.follow_swaync()
        self.refresh()
        GLib.timeout_add(1000, self.tick)

    # --- following the notification panel ----------------------------------
    def follow_swaync(self):
        self.events = subprocess.Popen(
            ["swaync-client", "--subscribe"], stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, preexec_fn=die_with_parent)
        fd = self.events.stdout.fileno()
        os.set_blocking(fd, False)
        self.buffer = b""
        GLib.io_add_watch(fd, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP,
                          self.on_swaync)
        # In case the panel was closed again before we started listening.
        GLib.timeout_add(1500, lambda: (self.seen_open or self.close_card(), False)[1])

    def on_swaync(self, fd, condition):
        if not condition & GLib.IOCondition.IN:
            self.close_card()
            return False
        self.buffer += os.read(fd, 65536)
        *lines, self.buffer = self.buffer.split(b"\n")
        for line in filter(None, lines):
            try:
                visible = json.loads(line).get("visible")
            except ValueError:
                continue
            if visible:
                self.seen_open = True
                self.sync_visibility()
            elif self.seen_open:
                self.close_card()
        return True

    def sync_visibility(self):
        if self.closing:
            return
        if self.name and self.seen_open:
            if not self.get_visible():
                self.room.show_all()
                self.show_state()
                self.show_stream()
                self.show()
        elif self.get_visible():
            self.revealer.set_reveal_child(False)
            self.hide()

    def close_card(self, *_):
        if not self.closing:
            self.closing = True
            self.revealer.set_reveal_child(False)
            wait = SLIDE_MS + 40 if self.get_visible() else 0
            GLib.timeout_add(wait, lambda: os._exit(0))
        return True

    # --- players ------------------------------------------------------------
    def call(self, name, path, iface, method, args=None, timeout=400):
        try:
            return self.bus.call_sync(name, path, iface, method, args, None,
                                      Gio.DBusCallFlags.NO_AUTO_START, timeout, None).unpack()
        except GLib.Error:
            return None

    def players(self):
        found = {}
        names = self.call("org.freedesktop.DBus", "/org/freedesktop/DBus",
                          "org.freedesktop.DBus", "ListNames")
        for name in sorted(names[0] if names else []):
            # playerctld only mirrors the other players
            if name.startswith(PREFIX) and name != PREFIX + "playerctld":
                props = self.call(name, PATH, "org.freedesktop.DBus.Properties", "GetAll",
                                  GLib.Variant("(s)", (PLAYER,)))
                if props and props[0].get("Metadata"):
                    found[name] = props[0]
        return found

    def owner_changed(self, *args):
        if args[5].unpack()[0].startswith(PREFIX):
            self.queue_refresh()

    def queue_refresh(self, *_):
        if not self.pending:
            self.pending = GLib.timeout_add(120, self.refresh)

    def refresh(self):
        self.pending = 0
        found = self.players()
        self.all = list(found)
        if self.chosen not in found:
            self.chosen = None
        playing = [n for n, p in found.items() if p.get("PlaybackStatus") == "Playing"]
        if self.chosen:
            self.name = self.chosen
        elif playing:
            self.name = self.name if self.name in playing else playing[0]
        elif self.name not in found:
            self.name = self.all[0] if self.all else None
        self.state = found.get(self.name, {})
        if self.name:
            self.show_state()
            if self.get_visible():
                self.show_stream()
        self.sync_visibility()
        return False

    def send(self, method, args=None):
        """Fire and forget; the player's change signal updates the card."""
        self.bus.call(self.name, PATH, PLAYER, method, args, None,
                      Gio.DBusCallFlags.NONE, 3000, None, None)

    def set_property(self, key, value):
        self.bus.call(self.name, PATH, "org.freedesktop.DBus.Properties", "Set",
                      GLib.Variant("(ssv)", (PLAYER, key, value)), None,
                      Gio.DBusCallFlags.NONE, 3000, None, None)

    # --- layout -------------------------------------------------------------
    def build(self):
        frame = Gtk.EventBox(name="media")
        frame.set_size_request(WIDTH, self.full_height)
        self.room.set_size_request(WIDTH + GAP, self.full_height + self.gap)
        frame.connect("draw", self.draw_backdrop)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)
        frame.add(box)
        self.frame = frame
        (frame.set_margin_bottom if self.low else frame.set_margin_top)(self.gap)
        (frame.set_margin_start if self.left else frame.set_margin_end)(GAP)
        self.revealer.add(frame)

        top = Gtk.Box(spacing=12)
        self.picture = Gtk.DrawingArea()
        self.picture.set_size_request(ART, ART)
        self.picture.connect("draw", self.draw_art)
        cover_button = Gtk.EventBox(valign=Gtk.Align.CENTER)
        cover_button.add(self.picture)
        cover_button.connect("button-press-event", lambda *_: self.raise_player())
        top.pack_start(cover_button, False, False, 0)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        self.source = button("", self.next_player, "source")
        self.source.set_halign(Gtk.Align.START)
        self.song = label("", "song")
        self.song.set_line_wrap(True)
        self.song.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.song.set_lines(2)
        self.artist = label("")
        self.album = label("", "dim")
        for w in (self.song, self.artist, self.album):
            w.set_max_width_chars(22)  # or a long title would stretch the card
        for w in (self.source, self.song, self.artist, self.album):
            words.pack_start(w, False, False, 0)
        top.pack_start(words, True, True, 0)
        box.pack_start(top, False, False, 0)

        self.seek_row = Gtk.Box(spacing=8)
        self.now, self.total = Gtk.Label(label="0:00"), Gtk.Label(label="0:00")
        for w in (self.now, self.total):
            w.get_style_context().add_class("dim")
        self.bar = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.001)
        self.bar.set_draw_value(False)
        self.bar.connect("button-press-event", self.grab_bar, True)
        self.bar.connect("button-release-event", self.grab_bar, False)
        self.bar.connect("value-changed", self.bar_moved)
        self.bar.connect("scroll-event", self.scrolled)
        self.seek_row.pack_start(self.now, False, False, 0)
        self.seek_row.pack_start(self.bar, True, True, 0)
        self.seek_row.pack_start(self.total, False, False, 0)
        box.pack_start(self.seek_row, False, False, 0)

        controls = Gtk.Box(spacing=4, halign=Gtk.Align.CENTER)
        self.shuffle = button(SHUFFLE, self.toggle_shuffle, "media")
        self.previous = button(PREVIOUS, lambda: self.send("Previous"), "media")
        self.play = button(PLAY, lambda: self.send("PlayPause"), "media", "play")
        self.next = button(NEXT, lambda: self.send("Next"), "media")
        self.repeat = button(REPEAT, self.cycle_repeat, "media")
        self.back = button(BACK_10, lambda: self.skip(-10), "media")
        self.forward = button(FORWARD_10, lambda: self.skip(10), "media")
        for w in (self.shuffle, self.previous, self.back, self.play, self.forward, self.next,
                  self.repeat):
            controls.pack_start(w, False, False, 0)
        box.pack_start(controls, False, False, 0)

        self.volume_row = Gtk.Box()
        self.mute = button(VOLUME, self.toggle_mute)
        self.volume = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.volume.set_draw_value(False)
        self.volume.connect("value-changed", self.volume_moved)
        self.percent = Gtk.Label(width_chars=5, xalign=1)
        self.volume_row.pack_start(self.mute, False, False, 0)
        self.volume_row.pack_start(self.volume, True, True, 0)
        self.volume_row.pack_start(self.percent, False, False, 0)
        box.pack_start(self.volume_row, False, False, 0)

        self.vinyl = Turntable()
        platter = Gtk.EventBox()  # clicking the record plays or pauses, too
        platter.add(self.vinyl)
        platter.connect("button-press-event", lambda *_: (self.send("PlayPause"), True)[1])
        box.pack_start(platter, True, True, 0)

    def show_state(self):
        s, meta = self.state, self.state.get("Metadata", {})

        def text(value):
            return ", ".join(map(str, value)) if isinstance(value, list) else str(value or "")

        app = self.name[len(PREFIX):].split(".")[0].replace("_", " ").title()
        many = len(self.all) > 1
        self.source.get_child().set_text(
            f"{app}  {self.all.index(self.name) + 1}/{len(self.all)}  \U000f0142" if many else app)
        self.source.set_sensitive(many)
        song, album = text(meta.get("xesam:title")), text(meta.get("xesam:album"))
        self.song.set_text(song or "Unknown title")
        for w, value in ((self.artist, text(meta.get("xesam:artist"))),
                         (self.album, "" if album == song else album)):
            w.set_text(value)
            w.set_visible(bool(value))

        length = meta.get("mpris:length")
        self.length = int(length) if isinstance(length, (int, float)) else 0
        self.seek_row.set_visible(self.length > 0)  # live streams have no length
        self.bar.set_sensitive(bool(s.get("CanSeek")))
        self.total.set_text(clock(self.length))

        playing = s.get("PlaybackStatus") == "Playing"
        self.play.get_child().set_text(PAUSE if playing else PLAY)
        self.vinyl.set_playing(playing)
        self.play.set_sensitive(s.get("CanPause" if playing else "CanPlay", True))
        self.previous.set_sensitive(s.get("CanGoPrevious", False))
        self.next.set_sensitive(s.get("CanGoNext", False))
        # Not every player offers these two
        self.shuffle.set_visible("Shuffle" in s)
        self.repeat.set_visible("LoopStatus" in s)
        loop = s.get("LoopStatus")
        self.repeat.get_child().set_text(REPEAT_ONE if loop == "Track" else REPEAT)
        for w, on in ((self.shuffle, s.get("Shuffle")), (self.repeat, loop in ("Track", "Playlist"))):
            ctx = w.get_style_context()
            (ctx.add_class if on else ctx.remove_class)("on")

        self.back.set_visible(bool(s.get("CanSeek")) and self.length > 0)
        self.forward.set_visible(self.back.get_visible())
        self.show_position()
        url = meta.get("mpris:artUrl") or ""
        if url != self.art_url:
            self.art_url = url
            self.set_art(None)
            if url:
                threading.Thread(target=self.fetch_art, args=(url,), daemon=True).start()

    # --- this player's volume -------------------------------------------------
    def find_stream(self):
        """The player's own stream in the sound server, matched by program name."""
        app = self.name[len(PREFIX):].split(".")[0].lower()
        try:
            r = subprocess.run(["pactl", "-f", "json", "list", "sink-inputs"], timeout=2,
                               capture_output=True, text=True, env=dict(os.environ, LC_ALL="C"))
            streams = json.loads(r.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None
        for s in streams:
            p = s["properties"]
            names = (p.get("application.name", ""), p.get("application.process.binary", ""))
            if any(app in n.lower() for n in names):
                return s["index"], [c["value"] for c in s["volume"].values()], s["mute"]
        return None

    def show_stream(self):
        self.stream = self.find_stream()
        self.volume_row.set_visible(bool(self.stream))
        if self.stream:
            _index, channels, muted = self.stream
            level = round(max(channels) * 100 / 65536)
            self.updating = True
            self.volume.set_value(level)
            self.updating = False
            self.percent.set_text(f"{level}%")
            self.mute.get_child().set_text(MUTED if muted else VOLUME)

    def volume_moved(self, scale):
        level = round(scale.get_value())
        self.percent.set_text(f"{level}%")
        if not self.updating and self.stream:
            subprocess.Popen(["pactl", "set-sink-input-volume", str(self.stream[0]), f"{level}%"])

    def toggle_mute(self):
        if self.stream:
            subprocess.run(["pactl", "set-sink-input-mute", str(self.stream[0]), "toggle"],
                           check=False)
            self.show_stream()

    # --- album art ------------------------------------------------------------
    def fetch_art(self, url):
        try:
            pixbuf = load_art(url)
        except (OSError, ValueError, IndexError, GLib.Error):
            pixbuf = None
        GLib.idle_add(lambda: (url == self.art_url and self.set_art(pixbuf), False)[1])

    def set_art(self, pixbuf):
        self.art = pixbuf
        # Shrinking to a few pixels and stretching back is a cheap blur.
        self.backdrop = pixbuf and cover(pixbuf, 40, 20).scale_simple(
            10, 5, GdkPixbuf.InterpType.BILINEAR)
        self.big = None
        self.vinyl.set_art(pixbuf)
        self.picture.queue_draw()
        self.frame.queue_draw()

    def draw_backdrop(self, widget, cr):
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        ctx = widget.get_style_context()
        color = ctx.lookup_color("background")[1]
        Gdk.cairo_set_source_rgba(cr, color)
        cr.paint()
        if self.backdrop:
            if self.big is None or (self.big.get_width(), self.big.get_height()) != (w, h):
                self.big = self.backdrop.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
            Gdk.cairo_set_source_pixbuf(cr, self.big, 0, 0)
            cr.paint_with_alpha(0.32)
        Gdk.cairo_set_source_rgba(cr, ctx.lookup_color("frame")[1])
        cr.set_line_width(4)  # half of it falls outside, leaving 2px
        cr.rectangle(0, 0, w, h)
        cr.stroke()
        return False

    def draw_art(self, widget, cr):
        ctx = widget.get_style_context()
        if self.art:
            k = widget.get_scale_factor()
            cr.save()
            cr.scale(1 / k, 1 / k)
            Gdk.cairo_set_source_pixbuf(cr, cover(self.art, ART * k, ART * k), 0, 0)
            cr.paint()
            cr.restore()
        else:
            Gdk.cairo_set_source_rgba(cr, ctx.lookup_color("second-background")[1])
            cr.paint()
            note = widget.create_pango_layout("\U000f0387")
            note.set_font_description(Pango.FontDescription("Iosevka Nerd Font 30"))
            w, h = note.get_pixel_size()
            Gdk.cairo_set_source_rgba(cr, ctx.lookup_color("borders")[1])
            cr.move_to((ART - w) / 2, (ART - h) / 2)
            PangoCairo.show_layout(cr, note)
        Gdk.cairo_set_source_rgba(cr, ctx.lookup_color("borders")[1])
        cr.set_line_width(2)
        cr.rectangle(0, 0, ART, ART)
        cr.stroke()

    # --- position -------------------------------------------------------------
    def tick(self):
        if self.get_visible() and self.state.get("PlaybackStatus") == "Playing":
            self.show_position()
        return True

    def show_position(self):
        if self.dragging or not self.length or not self.name:
            return
        # Players don't announce their position, so it has to be asked for.
        reply = self.call(self.name, PATH, "org.freedesktop.DBus.Properties", "Get",
                          GLib.Variant("(ss)", (PLAYER, "Position")))
        position = min(reply[0], self.length) if reply else 0
        self.updating = True
        self.bar.set_value(position / self.length)
        self.updating = False
        self.vinyl.set_progress(position / self.length)
        self.now.set_text(clock(position))

    def grab_bar(self, _w, _event, held):
        self.dragging = held
        if not held:
            self.seek(self.bar.get_value())
        return False

    def bar_moved(self, bar):
        if not self.updating:
            self.now.set_text(clock(bar.get_value() * self.length))

    def scrolled(self, bar, event):
        """Scrolling over the bar skips 5 seconds."""
        bar.stop_emission_by_name("scroll-event")
        ok, _dx, dy = event.get_scroll_deltas()
        step = -dy if ok else {Gdk.ScrollDirection.UP: 1, Gdk.ScrollDirection.DOWN: -1}.get(
            event.direction, 0)
        if step and self.state.get("CanSeek"):
            self.skip(step * 5)
        return True

    def skip(self, seconds):
        self.send("Seek", GLib.Variant("(x)", (int(seconds * 1_000_000),)))
        GLib.timeout_add(200, lambda: (self.show_position(), False)[1])

    def seek(self, fraction):
        track = self.state.get("Metadata", {}).get("mpris:trackid")
        target = int(fraction * self.length)
        if isinstance(track, str) and track.startswith("/"):
            self.send("SetPosition", GLib.Variant("(ox)", (track, target)))
        else:  # no valid track id: move relative to where it is now
            reply = self.call(self.name, PATH, "org.freedesktop.DBus.Properties", "Get",
                              GLib.Variant("(ss)", (PLAYER, "Position")))
            if reply:
                self.send("Seek", GLib.Variant("(x)", (target - reply[0],)))
        GLib.timeout_add(300, lambda: (self.show_position(), False)[1])

    # --- buttons --------------------------------------------------------------
    def toggle_shuffle(self):
        self.set_property("Shuffle", GLib.Variant("b", not self.state.get("Shuffle")))

    def cycle_repeat(self):
        after = {"None": "Playlist", "Playlist": "Track", "Track": "None"}
        self.set_property("LoopStatus",
                          GLib.Variant("s", after.get(self.state.get("LoopStatus"), "None")))

    def next_player(self):
        if self.all:
            self.chosen = self.all[(self.all.index(self.name) + 1) % len(self.all)]
            self.refresh()

    def raise_player(self):
        """Clicking the cover brings the player's window forward, if it allows that."""
        self.bus.call(self.name, PATH, "org.mpris.MediaPlayer2", "Raise", None, None,
                      Gio.DBusCallFlags.NONE, 2000, None, None)
        return True
