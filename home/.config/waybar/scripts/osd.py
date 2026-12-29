#!/usr/bin/python3
"""Volume and brightness keys, with a small popup.

  osd.py volume up|down|mute      osd.py mic mute      osd.py brightness up|down

The change is made first. The popup belongs to a helper that this starts when needed and
that leaves by itself after two quiet minutes.
"""
import fcntl
import os
import re
import socket
import subprocess
import sys

RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SOCKET = RUN + "/waybar-osd.sock"
SHOW_MS, LEAVE_MS = 1300, 120000
SINK, SOURCE = "@DEFAULT_AUDIO_SINK@", "@DEFAULT_AUDIO_SOURCE@"
ACTIONS = {
    ("volume", "up"): ["wpctl", "set-volume", "-l", "1", SINK, "5%+"],
    ("volume", "down"): ["wpctl", "set-volume", SINK, "5%-"],
    ("volume", "mute"): ["wpctl", "set-mute", SINK, "toggle"],
    ("mic", "mute"): ["wpctl", "set-mute", SOURCE, "toggle"],
    ("brightness", "up"): ["brightnessctl", "-q", "-e4", "-n2", "set", "5%+"],
    ("brightness", "down"): ["brightnessctl", "-q", "-e4", "-n2", "set", "5%-"],
}


def output(*command):
    return subprocess.run(command, capture_output=True, text=True, timeout=3).stdout


def state(kind):
    """(icon, percent, whether it is on)"""
    if kind == "brightness":
        level = int(re.search(r",(\d+)%", output("brightnessctl", "-m"))[1])
        return "\U000f00de" if level < 35 else "\U000f00df" if level < 70 else "\U000f00e0", level, True
    text = output("wpctl", "get-volume", SOURCE if kind == "mic" else SINK)
    level, on = round(float(re.search(r"[\d.]+", text)[0]) * 100), "MUTED" not in text
    if kind == "mic":
        return "\U000f036c" if on else "\U000f036d", level, on
    icon = "\U000f057f" if level < 34 else "\U000f0580" if level < 67 else "\U000f057e"
    return icon if on and level else "\U000f075f", level, on


def send(message):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.connect(SOCKET)
            s.send(message.encode())
        return True
    except OSError:
        return False


def serve(message):
    lock = open(SOCKET + ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:  # another one is starting
        return
    if os.path.exists(SOCKET):
        os.unlink(SOCKET)
    inbox = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    inbox.bind(SOCKET)
    inbox.setblocking(False)

    sys.dont_write_bytecode = True
    import cairo
    import traymenu
    from gi.repository import GLib, Gtk, GtkLayerShell

    traymenu.load_css()
    window = Gtk.Window()
    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_namespace(window, "waybar-osd")
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.BOTTOM, True)
    GtkLayerShell.set_margin(window, GtkLayerShell.Edge.BOTTOM, 90)
    window.set_app_paintable(True)
    window.set_visual(window.get_screen().get_rgba_visual() or window.get_visual())
    card = Gtk.Box(name="card", spacing=14)
    icon = Gtk.Label(width_chars=2)
    icon.get_style_context().add_class("song")
    bar = Gtk.ProgressBar(valign=Gtk.Align.CENTER)
    bar.set_size_request(220, -1)
    number = Gtk.Label(width_chars=5, xalign=1)
    for w in (icon, bar, number):
        card.pack_start(w, False, False, 4)
    window.add(card)
    card.show_all()
    # Clicks go through to whatever is below.
    window.connect("realize", lambda w: w.input_shape_combine_region(cairo.Region()))
    timers = {}

    def later(name, ms, action):
        if name in timers:
            GLib.source_remove(timers[name])

        def run():
            del timers[name]
            action()
            return False
        timers[name] = GLib.timeout_add(ms, run)

    def show(kind):
        try:
            sign, level, on = state(kind)
        except (OSError, TypeError, ValueError, subprocess.SubprocessError):
            return
        if not window.get_visible():
            traymenu.load_css()  # the theme may have changed
        icon.set_text(sign)
        bar.set_fraction(min(level / 100, 1) if on else 0)
        number.set_text(f"{level}%" if on else "muted")
        window.show()
        later("hide", SHOW_MS, window.hide)
        later("leave", LEAVE_MS, lambda: os._exit(0))

    def arrived(*_):
        kind = None
        try:
            while True:
                kind = inbox.recv(64).decode()
        except BlockingIOError:
            pass
        if kind:
            show(kind)
        return True

    GLib.io_add_watch(inbox.fileno(), GLib.IO_IN, arrived)
    show(message)
    Gtk.main()


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--serve":
        serve(sys.argv[2])
        return
    command = ACTIONS.get(tuple(sys.argv[1:]))
    if not command:
        sys.exit(__doc__)
    subprocess.run(command, check=False, timeout=3)
    if not send(sys.argv[1]):
        subprocess.Popen([sys.executable, os.path.realpath(__file__), "--serve", sys.argv[1]],
                         start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
