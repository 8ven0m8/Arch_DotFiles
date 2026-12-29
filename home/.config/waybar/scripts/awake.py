#!/usr/bin/python3
"""The eye button: keeps the laptop awake, and sets what happens when it doesn't.

  awake.py on [MINUTES]   stay awake, for that long or until turned off
  awake.py off            let the screen lock by itself again
  awake.py toggle         switch between the two
  awake.py login          apply the after-a-restart choice (run by hyprland.lua)
  awake.py icon           print the icon for the bar

Staying awake is a systemd idle inhibitor, which hypridle respects. The times are kept in
~/.config/waybar/awake.json, and hypridle.conf is written from them.
"""
import json
import os
import subprocess
import sys
import time

SETTINGS = os.path.expanduser("~/.config/waybar/awake.json")
HYPRIDLE = os.path.expanduser("~/.config/hypr/hypridle.conf")
UNTIL = os.path.join(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"), "stay-awake")
UNIT = "stay-awake.service"
SIGNAL = "RTMIN+9"
ICON_ON, ICON_OFF = "\U0000f06e", "\U0000f070"
# Minutes without mouse or keyboard; 0 means never.
DEFAULTS = {"lock": 30, "screen": 0, "sleep": 0, "startup": False}
ACTIONS = {
    "lock": ("pidof hyprlock || hyprlock", None),
    "screen": ("hyprctl dispatch 'hl.dsp.dpms({ action = \"off\" })'",
               "hyprctl dispatch 'hl.dsp.dpms({ action = \"on\" })'"),
    "sleep": ("(pidof hyprlock || hyprlock --immediate-render) & sleep 1.5; systemctl suspend", None),
}


def load():
    settings = dict(DEFAULTS)
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = json.load(f)
        for key in ACTIONS:
            settings[key] = max(int(saved.get(key, settings[key])), 0)
        settings["startup"] = bool(saved.get("startup", False))
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # missing or damaged file: use the defaults
    return settings


def write(path, text):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def save(settings):
    write(SETTINGS, json.dumps(settings, indent=2) + "\n")


def hypridle_conf(settings):
    text = ("# Written by the eye button's panel (waybar/scripts/awake.py). Change the times there.\n"
            "general {\n    lock_cmd = pidof hyprlock || hyprlock\n"
            "    after_sleep_cmd = " + ACTIONS["screen"][1] + "\n}\n")
    for key, (command, undo) in ACTIONS.items():
        if settings[key]:
            text += f"\nlistener {{\n    timeout = {settings[key] * 60}\n    on-timeout = {command}\n"
            text += f"    on-resume = {undo}\n}}\n" if undo else "}\n"
    return text


def apply_times(settings):
    """Save the times and restart hypridle with them. Returns an error message or ""."""
    try:
        save(settings)
        write(HYPRIDLE, hypridle_conf(settings))
    except OSError as e:
        return f"Could not save: {e}"
    subprocess.run(["pkill", "-x", "hypridle"], check=False)
    for _ in range(50):  # two can't run at once
        if subprocess.run(["pgrep", "-x", "hypridle"], capture_output=True).returncode:
            break
        time.sleep(0.02)
    try:
        subprocess.Popen(["hypridle"], start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        return f"hypridle did not start: {e}"
    return ""


def systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def is_on():
    return systemctl("is-active", UNIT).stdout.strip() in ("active", "activating")


def until():
    """When it ends by itself (seconds since 1970), or 0 for no limit."""
    try:
        with open(UNTIL) as f:
            return int(f.read())
    except (OSError, ValueError):
        return 0


def refresh_bar():
    subprocess.run(["pkill", "-" + SIGNAL, "-x", "waybar"], check=False)


def set_on(on, minutes=0):
    """Returns an error message, or an empty string."""
    systemctl("stop", UNIT)
    systemctl("reset-failed", UNIT)
    error = ""
    if on:
        end = int(time.time() + minutes * 60) if minutes else 0
        with open(UNTIL, "w") as f:
            f.write(str(end))
        # Compares clock times, so time spent asleep counts as well.
        wait = f"while [ $(date +%s) -lt {end} ]; do sleep 5; done" if end else "exec sleep infinity"
        r = subprocess.run(
            ["systemd-run", "--user", "--quiet", "--collect", "--unit=" + UNIT,
             "--description=Keeps the screen awake (eye button)",
             "-p", f"ExecStopPost=-/usr/bin/pkill -{SIGNAL} -x waybar",
             "systemd-inhibit", "--what=idle", "--mode=block", "--who=Eye button",
             "--why=Keep the screen awake", "sh", "-c", wait],
            capture_output=True, text=True)
        error = r.stderr.strip() if r.returncode else ""
    refresh_bar()
    return error


def main():
    args = sys.argv[1:]
    error = ""
    if args == ["icon"]:
        print(ICON_ON if is_on() else ICON_OFF)
    elif args == ["toggle"]:
        error = set_on(not is_on())
    elif args == ["off"]:
        error = set_on(False)
    elif args == ["login"]:
        error = set_on(load()["startup"])
    elif args[:1] == ["on"] and len(args) <= 2 and all(a.isdigit() for a in args[1:]):
        error = set_on(True, int(args[1]) if len(args) == 2 else 0)
    else:
        sys.exit(__doc__)
    if error:
        subprocess.run(["notify-send", "-a", "Keep awake", "Keep awake", error], check=False)


if __name__ == "__main__":
    main()
