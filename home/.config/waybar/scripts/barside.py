#!/usr/bin/python3
"""Move the bar to another side of the screen: barside.py top|bottom|left|right

Waybar's config includes sides/now.json, which this writes. The trays ask side() where to
come from, and the notification panel and the launcher get their new place here. Hyprland then turns
the workspaces to match (workspaces_follow_bar in hyprland.lua).
"""
import json
import os
import re
import signal
import subprocess
import sys

CONFIG = os.path.expanduser("~/.config/")
NOW = CONFIG + "waybar/sides/now.json"
RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SIDES = ("top", "bottom", "left", "right")

# Where the notification panel goes (the bell is at the right or lower end of the bar), its
# margins (top, right, bottom, left), and where it slides in from.
PANEL = {"top": ("right", "top", (4, 10, 10, 0), "translateY(-640px)"),
         "bottom": ("right", "bottom", (10, 10, 4, 0), "translateY(640px)"),
         "left": ("left", "bottom", (10, 0, 10, 4), "translateX(-400px)"),
         "right": ("right", "bottom", (10, 4, 10, 0), "translateX(400px)")}
LAUNCHER = {"top": (0, 4), "bottom": (0, -4), "left": (4, 0), "right": (-4, 0)}


def side():
    try:
        with open(NOW, encoding="utf-8") as f:
            found = json.load(f)["position"]
    except (OSError, ValueError, KeyError, TypeError):
        return "top"
    return found if found in SIDES else "top"


def replace(path, *changes):
    """Each change is (pattern, new text) and has to fit exactly once."""
    with open(path, encoding="utf-8") as f:
        old = text = f.read()
    for pattern, new in changes:
        text, n = re.subn(pattern, lambda _m, new=new: new, text, flags=re.M)
        if n != 1:
            raise ValueError(f"{path}: {pattern} found {n} times")
    if text != old:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(path + ".tmp", os.stat(path).st_mode)
        os.replace(path + ".tmp", path)


def write(new):
    upright = new in ("left", "right")
    now = {"position": new, "include": [f"~/.config/waybar/sides/{'vertical' if upright else 'horizontal'}.json"]}
    if upright:
        now["hyprland/window"] = {"rotate": 90 if new == "left" else 270}
    with open(NOW + ".tmp", "w", encoding="utf-8") as f:
        f.write(json.dumps(now, indent=4) + "\n")
    os.replace(NOW + ".tmp", NOW)

    x, y, margins, start = PANEL[new]
    replace(CONFIG + "swaync/config.json",
            (r'"control-center-positionX": "\w+"', f'"control-center-positionX": "{x}"'),
            (r'"control-center-positionY": "\w+"', f'"control-center-positionY": "{y}"'),
            *((rf'"control-center-margin-{edge}": \d+', f'"control-center-margin-{edge}": {size}')
              for edge, size in zip(("top", "right", "bottom", "left"), margins)))
    replace(CONFIG + "swaync/style.css",
            (r"^  from \{ transform: translate[XY]\(-?\d+px\); \}$", f"  from {{ transform: {start}; }}"))
    x, y = LAUNCHER[new]
    replace(CONFIG + "wofi/config", (r"^location=\w+$", f"location={new}"),
            (r"^xoffset=-?\d+$", f"xoffset={x}"), (r"^yoffset=-?\d+$", f"yoffset={y}"))


def close_tray():
    """An open tray would stay behind where the bar was."""
    try:
        with open(RUN + "/waybar-traymenu", encoding="utf-8") as f:
            pid = int(f.read().split()[0])
        with open(f"/proc/{pid}/cmdline", encoding="utf-8") as f:
            if "traymenu.py" in f.read():
                os.kill(pid, signal.SIGTERM)
    except (OSError, ValueError, IndexError):
        pass


def move(new):
    if new == side():
        return
    if os.getpid() != os.getpgrp():
        os.setsid()  # Waybar ends what it started when it reloads
    close_tray()
    subprocess.run(["swaync-client", "-cp", "-sw"], check=False, stdout=subprocess.DEVNULL)
    write(new)
    subprocess.run(["pkill", "-USR2", "-x", "waybar"], check=False)
    subprocess.run(["hyprctl", "eval", "workspaces_follow_bar()"], check=False, stdout=subprocess.DEVNULL)
    for option in ("-R", "-rs"):
        subprocess.run(["swaync-client", option, "-sw"], check=False, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in SIDES:
        sys.exit(__doc__)
    move(sys.argv[1])
