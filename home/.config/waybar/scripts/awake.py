#!/usr/bin/python3
"""The eye button: keeps the laptop awake, and sets what happens when it doesn't.

  awake.py on [MINUTES]   stay awake, for that long or until turned off
  awake.py off            let the screen lock by itself again
  awake.py toggle         switch between the two (also ends server mode)
  awake.py server on|off  server mode: keep running with the lid closed and the screen off
  awake.py away           lock and turn the screen off (run by hypridle in server mode)
  awake.py lid closed|open  what the lid does in server mode (run by hyprland.lua)
  awake.py login          apply the after-a-restart choice (run by hyprland.lua)
  awake.py icon           print the icon for the bar

Staying awake is a systemd idle inhibitor, which hypridle respects. The times are kept in
~/.config/waybar/awake.json, and hypridle.conf is written from them.

Server mode is another inhibitor, which stops the lid from sending the laptop to sleep. While it
is on, hypridle locks and turns the screen off after a minute, and never sleeps. Choosing sleep
in the power menu still works. It ends with a restart.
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
SERVER = "server-mode.service"
SERVER_SCREEN_S = 60
SIGNAL = "RTMIN+9"
ICON_ON, ICON_OFF, ICON_SERVER = "\U0000f06e", "\U0000f070", "\U000f048b"
LOCKSCREEN = os.path.expanduser("~/.config/hypr/hyprlock.conf")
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


def hypridle_conf(settings, server=False):
    text = ("# Written by the eye button's panel (waybar/scripts/awake.py). Change the times there.\n"
            "general {\n    lock_cmd = pidof hyprlock || hyprlock\n"
            "    after_sleep_cmd = " + ACTIONS["screen"][1] + "\n}\n")
    if server:
        on = ACTIONS["screen"][1]
        return text + (f"\n# Server mode\nlistener {{\n    timeout = {SERVER_SCREEN_S}\n"
                       "    on-timeout = ~/.config/waybar/scripts/awake.py away\n"
                       f"    on-resume = {on}\n}}\n")
    for key, (command, undo) in ACTIONS.items():
        if settings[key]:
            text += f"\nlistener {{\n    timeout = {settings[key] * 60}\n    on-timeout = {command}\n"
            text += f"    on-resume = {undo}\n}}\n" if undo else "}\n"
    return text


def apply_times(settings):
    """Save the times and restart hypridle with them. Returns an error message or ""."""
    try:
        save(settings)
        write(HYPRIDLE, hypridle_conf(settings, is_server()))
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


def runs(unit):
    return systemctl("is-active", unit).stdout.strip() in ("active", "activating")


def is_on():
    return runs(UNIT)


def is_server():
    return runs(SERVER)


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


def set_server(on):
    """Returns an error message, or an empty string."""
    error = ""
    if on:
        set_on(False)  # that one would keep the screen on
        systemctl("reset-failed", SERVER)
        r = subprocess.run(
            ["systemd-run", "--user", "--quiet", "--collect", "--unit=" + SERVER,
             "--description=Server mode (eye button)",
             "systemd-inhibit", "--what=handle-lid-switch", "--mode=block", "--who=Server mode",
             "--why=Keep running with the lid closed", "sleep", "infinity"],
            capture_output=True, text=True)
        error = r.stderr.strip() if r.returncode else ""
        time.sleep(0.3)  # it ends at once if it isn't allowed to
        if not error and not is_server():
            error = "Server mode did not start"
    else:
        systemctl("stop", SERVER)
        screen(True)  # hypridle forgets that it turned the screen off
    error = apply_times(load()) or error
    refresh_bar()
    return error


def screen(on):
    subprocess.run(ACTIONS["screen"][1 if on else 0], shell=True, check=False, stdout=subprocess.DEVNULL)


def screens():
    r = subprocess.run(["hyprctl", "monitors", "-j"], capture_output=True, text=True)
    try:
        return len(json.loads(r.stdout))
    except (ValueError, TypeError):
        return 1


def away():
    if subprocess.run(["pidof", "hyprlock"], capture_output=True).returncode:
        command = ["hyprlock", "--immediate-render"]
        try:  # a logo that stands still: moving it costs 9% of a core, also with the screen off
            with open(LOCKSCREEN, encoding="utf-8") as f:
                text = f.read()
            still = os.path.join(os.path.dirname(UNTIL), "hyprlock-still.conf")
            write(still, text.replace("cmd[update:125]", "cmd[update:0]"))
            command += ["-c", still]
        except OSError:
            pass
        subprocess.Popen(command, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
    screen(False)


def lid(closed):
    if not closed:
        screen(True)
    elif is_server() and screens() < 2:  # with another screen you can go on working there
        away()


def main():
    args = sys.argv[1:]
    error = ""
    if args == ["icon"]:
        print(ICON_SERVER if is_server() else ICON_ON if is_on() else ICON_OFF)
    elif args == ["toggle"]:
        error = set_server(False) if is_server() else set_on(not is_on())
    elif args == ["off"]:
        error = set_on(False)
    elif args == ["login"]:
        settings = load()
        error = set_on(settings["startup"])
        try:
            with open(HYPRIDLE, encoding="utf-8") as f:
                old = f.read()
        except OSError:
            old = ""
        if old != hypridle_conf(settings, is_server()):  # server mode was on before the restart
            error = apply_times(settings) or error
    elif args in (["server", "on"], ["server", "off"]):
        error = set_server(args[1] == "on")
    elif args == ["away"]:
        away()
    elif args in (["lid", "closed"], ["lid", "open"]):
        lid(args[1] == "closed")
    elif args[:1] == ["on"] and len(args) <= 2 and all(a.isdigit() for a in args[1:]):
        error = set_on(True, int(args[1]) if len(args) == 2 else 0)
    else:
        sys.exit(__doc__)
    if error:
        subprocess.run(["notify-send", "-a", "Keep awake", "Keep awake", error], check=False)


if __name__ == "__main__":
    main()
