#!/usr/bin/python3
"""Starts swaync so that notifications show the icon of the app they came from.

Many apps send no icon. swaync then looks for a launcher file with the app's name, but
"Brave" for example has brave-browser.desktop. So this makes a folder of small launcher files
under the names that apps go by, which only swaync gets to see. It is made again at each login.
"""
import os
import shutil

from gi.repository import Gio, GLib

DATA = os.path.expanduser("~/.local/share/notification-icons")
LOGO = os.path.expanduser("~/.config/waybar/icons/tailscale-symbolic.svg")
# The names that my own scripts and hyprshot use
OWN = {"battery": "battery-caution-symbolic", "calendar": "x-office-calendar-symbolic", "tailscale": LOGO, "capture": "camera-photo-symbolic",
       "hyprshot": "camera-photo-symbolic", "webcam": "camera-web-symbolic",
       "wallpaper": "preferences-desktop-wallpaper-symbolic", "keep awake": "view-reveal-symbolic"}


def names(app):
    """What an app may call itself: its name, its windows' class, its program and its id."""
    program = os.path.basename(app.get_executable() or "")
    ident = (app.get_id() or "").removesuffix(".desktop")
    found = [app.get_name(), app.get_startup_wm_class(), ident.rsplit(".", 1)[-1]]
    if program not in ("env", "sh", "bash", "flatpak", "python", "python3", "electron", "gtk-launch"):
        found.append(program)
    return [n.lower() for n in found if n and "/" not in n and not n.startswith(".")]


def aliases():
    """{name: (title, icon)}, without those that swaync finds by itself."""
    apps = [a for a in Gio.AppInfo.get_all() if a.get_icon()]
    known = {(a.get_id() or "").removesuffix(".desktop") for a in apps}
    found = {}
    # Apps with a place in the launcher first, and each app's best names before the others'.
    apps.sort(key=lambda a: (not a.should_show(), a.get_id() or ""))
    for rank in range(4):
        for a in apps:
            for name in names(a)[rank:rank + 1]:
                if name not in known:
                    found.setdefault(name, (a.get_name(), a.get_icon().to_string()))
    for name, icon in OWN.items():
        found[name] = (name.capitalize(), icon)
    return found


def main():
    shutil.rmtree(DATA, ignore_errors=True)
    os.makedirs(DATA + "/applications")
    for name, (title, icon) in aliases().items():
        entry = GLib.KeyFile()
        for key, value in (("Type", "Application"), ("Name", title), ("Icon", icon or ""), ("Exec", "true"),
                           ("NoDisplay", "true")):
            entry.set_string("Desktop Entry", key, value)
        entry.save_to_file(f"{DATA}/applications/{name}.desktop")
    others = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    os.environ["XDG_DATA_DIRS"] = f"{others}:{DATA}"


if __name__ == "__main__":
    try:
        main()
    except (OSError, GLib.Error) as e:
        print("No extra icons:", e)
    os.execvp("swaync", ["swaync"])
