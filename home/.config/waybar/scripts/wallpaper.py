#!/usr/bin/python3
"""Wallpaper folders for the wallpaper panel, SUPER+W and the timer.

  wallpaper.py next    show another picture from the selected folder
  wallpaper.py tick    the same, from the timer
  wallpaper.py login   start the timer if it is on (run by hyprland.lua)

Pictures come in a shuffled order without repeats until all have been shown. Folders and
choices are kept in ~/.config/waybar/wallpaper.json.
"""
import fcntl
import glob
import json
import os
import random
import subprocess
import sys

HOME = os.path.expanduser("~")
BASE = HOME + "/.config/backgrounds"
SETTINGS = HOME + "/.config/waybar/wallpaper.json"
STATE = HOME + "/.local/state/waybar-wallpaper.json"  # what is left of each shuffle
CACHE = HOME + "/.cache/awww"
UNIT = "wallpaper-timer"
TYPES = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif")
converting = None  # the process started by firefox()
STYLES = {  # name in the panel: options for awww
    "Fade": ["fade"], "Grow": ["grow", "--transition-pos", "0.5,0.5"], "Splash": ["any"],
    "Shrink": ["outer", "--transition-pos", "0.5,0.5"],
    "Wipe": ["wipe", "--transition-angle", "30"],
    "Wave": ["wave", "--transition-angle", "30", "--transition-wave", "40,40"],
    "Left": ["left"], "Right": ["right"], "Top": ["top"], "Bottom": ["bottom"],
    "Random": ["random"], "None": ["none"],
}
DEFAULTS = {"folders": [{"name": "Himalayas", "path": BASE + "/Himalayas", "theme": ""}],
            "selected": BASE + "/Himalayas", "style": "Grow", "seconds": 1, "every": 0}


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def load():
    saved = read_json(SETTINGS)
    s = {k: saved.get(k, v) for k, v in DEFAULTS.items()}
    if not isinstance(s["folders"], list):
        s["folders"] = DEFAULTS["folders"]
    s["folders"] = [{"name": str(f.get("name") or os.path.basename(f["path"])), "path": f["path"],
                     "theme": f.get("theme") or ""}
                    for f in s["folders"] if isinstance(f, dict) and isinstance(f.get("path"), str)]
    if s["folders"] and s["selected"] not in [f["path"] for f in s["folders"]]:
        s["selected"] = s["folders"][0]["path"]
    if s["style"] not in STYLES:
        s["style"] = DEFAULTS["style"]
    for key in ("seconds", "every"):
        if not isinstance(s[key], (int, float)) or s[key] < 0:
            s[key] = DEFAULTS[key]
    return s


def save(settings):
    write_json(SETTINGS, settings)


def pictures(folder):
    try:
        return sorted((e.path for e in os.scandir(folder)
                       if e.name.lower().endswith(TYPES) and not e.name.startswith(".") and e.is_file()),
                      key=lambda p: os.path.basename(p).lower())
    except OSError:
        return []


def current():
    try:
        out = subprocess.run(["awww", "query"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return next((line.split("image: ", 1)[1] for line in out.splitlines() if "image: " in line), "")


def remember(path):
    """awww restores each monitor's last picture by its path. Point all of them at this one,
    so a monitor that is unplugged now doesn't come back with an old or moved picture."""
    for file in glob.glob(CACHE + "/*/*"):
        try:
            with open(file, "rb") as f:
                head, _, last = f.read().rpartition(b"\0")
            if last.startswith(b"/") and last != os.fsencode(path):
                with open(file, "wb") as f:
                    f.write(head + b"\0" + os.fsencode(path))
        except OSError:
            pass


def firefox(path):
    """Put the picture where Firefox's new tab page finds it (see firefox-theme/userContent.css).
    Firefox reads it once, when it starts. Runs in the background and returns the process."""
    targets = [os.path.dirname(p) + "/wallpaper.jpg"
               for p in glob.glob(HOME + "/.mozilla/firefox/*/chrome/userContent.css")]
    if not targets:
        return None
    script = ('flock 9; magick "$1[0]" -resize 2560x1600^ -gravity center -extent 2560x1600 '
              '-quality 88 "$2.tmp.jpg" && mv "$2.tmp.jpg" "$2"; shift 2; '
              'for t; do cp "$0" "$t.tmp" && mv "$t.tmp" "$t"; done')
    first = targets[0]
    lock = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "wallpaper-firefox.lock"), "w")
    try:
        return subprocess.Popen(["nice", "sh", "-c", script, first, path, first, *targets[1:]],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True,
                                preexec_fn=lambda: os.dup2(lock.fileno(), 9), close_fds=False)
    except OSError:
        return None


def show(path, settings=None):
    """Returns an error message, or an empty string."""
    s = settings or load()
    command = ["awww", "img", path, "--transition-type", *STYLES[s["style"]],
               "--transition-duration", str(s["seconds"]), "--transition-fps", "60"]
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"Could not change the wallpaper: {e}"
    if r.returncode:
        return (r.stderr.strip() or "Could not change the wallpaper").splitlines()[-1]
    remember(path)
    global converting
    converting = firefox(path)
    folder = os.path.dirname(path)
    state = read_json(STATE)
    left = state.get(folder)
    if isinstance(left, list) and os.path.basename(path) in left:
        left.remove(os.path.basename(path))
        write_json(STATE, state)
    subprocess.run(["pkill", "-RTMIN+10", "-x", "waybar"], check=False)  # the name in the bar
    import themes
    return "\n".join(themes.follow(path) or [])


def following(folder):
    """The next picture of the shuffle, or None if the folder has none."""
    names = [os.path.basename(p) for p in pictures(folder)]
    if not names:
        return None
    state = read_json(STATE)
    left = state.get(folder)
    left = [n for n in left if n in names] if isinstance(left, list) else []
    now = current()
    shown = os.path.basename(now) if os.path.dirname(now) == folder else None
    if not left:
        left = random.sample(names, len(names))
    if left[0] == shown and len(names) > 1:  # never the one already on screen
        left = left[1:] + left[:1] if len(left) > 1 else random.sample(
            [n for n in names if n != shown], len(names) - 1)
    state[folder] = left
    write_json(STATE, state)
    return os.path.join(folder, left[0])


def show_next(settings=None):
    s = settings or load()
    if not s["folders"]:
        return "No wallpaper folder yet"
    path = following(s["selected"])
    return show(path, s) if path else "No pictures in " + s["selected"].replace(HOME, "~", 1)


def set_timer(minutes):
    """Start counting again, or stop if minutes is 0. Returns an error message or ""."""
    subprocess.run(["systemctl", "--user", "stop", UNIT + ".timer"], capture_output=True)
    if not minutes:
        return ""
    r = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--unit=" + UNIT,
                        f"--on-active={minutes}min", f"--on-unit-active={minutes}min",
                        "--timer-property=AccuracySec=5s", os.path.realpath(__file__), "tick"],
                       capture_output=True, text=True)
    return r.stderr.strip() if r.returncode else ""


def main():
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command not in ("next", "tick", "login"):
        sys.exit(__doc__)
    s = load()
    if command == "login":
        error = set_timer(s["every"])
    else:
        # One at a time, so holding SUPER+W doesn't show the same picture twice.
        with open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "wallpaper.lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            error = show_next(s)
        if command == "next" and s["every"]:
            set_timer(s["every"])
        if converting:
            converting.wait()  # the timer's unit would stop it when this exits
    if error:
        if command == "next":
            subprocess.run(["notify-send", "-a", "Wallpaper", "Wallpaper", error], check=False)
        sys.exit(error)


if __name__ == "__main__":
    main()
