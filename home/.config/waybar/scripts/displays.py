#!/usr/bin/python3
"""Screens: layout, resolution, scale, brightness and night light. Used by traymenu_display.py.

  displays.py login    start the night light if it is on (run by hyprland.lua)
  displays.py guard    go back to the previous settings unless they are confirmed in time

Choices are kept per monitor in ~/.config/hypr/displays.json. Hyprland gets them through
displays-data.lua, which displays.lua reads.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

HYPR = os.path.expanduser("~/.config/hypr/")
SETTINGS = HYPR + "displays.json"
DATA = HYPR + "displays-data.lua"
RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
PENDING = os.path.join(RUN, "displays-pending.json")
KEEP_SECONDS = 15
NIGHT_UNIT = "night-light.service"
NIGHT_CONFIG = os.path.expanduser("~/.config/waybar/night/")
NIGHT_START, NIGHT_END = 18, 6
SCALES = (1, 1.2, 1.25, 1.5, 1.6, 1.8, 2, 2.4, 2.5, 3)
NITS = 200  # how bright white is in normal content while HDR is on
VCP = {"brightness": "10", "contrast": "12", "volume": "62"}


def out(*command, timeout=8):
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        return r.stdout if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def write(path, text):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


# --- settings -----------------------------------------------------------------
def load():
    settings = {"layout": "extend", "screens": {}, "night": {"mode": "off", "warmth": 50}}
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            settings.update(json.load(f))
    except (OSError, ValueError):
        pass
    return settings


def lua(value):
    if isinstance(value, dict):
        return "{ " + ", ".join(f"[{json.dumps(k, ensure_ascii=False)}] = {lua(v)}" for k, v in value.items()) + " }"
    return json.dumps(value, ensure_ascii=False)


def save(settings):
    write(SETTINGS, json.dumps(settings, indent=2, ensure_ascii=False) + "\n")


def save_screens(settings):
    """Save, and have Hyprland use it now. Returns an error message or ""."""
    try:
        save(settings)
        if settings["screens"]:
            write(DATA, "-- Written by waybar/scripts/displays.py\nreturn "
                  + lua({"layout": settings["layout"], "screens": settings["screens"]}) + "\n")
        elif os.path.exists(DATA):
            os.unlink(DATA)
    except OSError as e:
        return f"Could not save: {e}"
    # The function is missing until displays.lua has loaded with data once, so then reload.
    r = out("hyprctl", "eval", "displays_reload()") if settings["screens"] else ""
    if r.strip() != "ok":
        out("hyprctl", "reload")
    return ""


# --- screens ------------------------------------------------------------------
def monitors():
    """What is connected, laptop first. Screens that are off are included."""
    try:
        found = json.loads(out("hyprctl", "monitors", "all", "-j") or "[]")
    except ValueError:
        return []
    result = []
    for m in found:
        if m["name"] == "FALLBACK":
            continue
        name = " ".join(w for w in (m.get("make", ""), m.get("model", "")) if w) or m["name"]
        laptop = m["name"].startswith("eDP")
        modes = set()
        for text in m.get("availableModes", []):
            parts = re.match(r"(\d+)x(\d+)@([\d.]+)Hz", text)
            if parts:
                modes.add((int(parts[1]), int(parts[2]), round(float(parts[3]), 2)))
        now = (m["width"], m["height"], round(m["refreshRate"], 2))
        if not any(a[:2] == now[:2] and abs(a[2] - now[2]) < 0.1 for a in modes):
            modes.add(now)
        result.append({
            "key": m.get("description") or m["name"], "port": m["name"], "laptop": laptop,
            "name": "Laptop screen" if laptop else name, "w": now[0], "h": now[1], "hz": now[2],
            "x": m["x"], "y": m["y"], "scale": round(m["scale"], 3), "transform": m["transform"],
            "on": not m["disabled"], "mirror": str(m.get("mirrorOf", "none")) != "none",
            "hdr": m.get("colorManagementPreset") in ("hdr", "hdredid"),
            "can_hdr": bool((m.get("hardwareDetails") or {}).get("hdr")),
            "focused": m["focused"], "modes": sorted(modes, reverse=True)})
    return sorted(result, key=lambda m: (not m["laptop"], m["port"]))


def layout(screens):
    """laptop, extend, mirror or external: how it is right now."""
    others = [m for m in screens if not m["laptop"]]
    if not any(m["on"] for m in others):
        return "laptop"
    if any(m["mirror"] for m in others):
        return "mirror"
    return "extend" if any(m["on"] for m in screens if m["laptop"]) else "external"


def place(m, screens):
    """Which side of the laptop screen it is on."""
    laptop = next((s for s in screens if s["laptop"]), None)
    if not laptop:
        return "right"

    def middle(s):
        w, h = s["w"] / s["scale"], s["h"] / s["scale"]
        if s["transform"] % 2:
            w, h = h, w
        return s["x"] + w / 2, s["y"] + h / 2, w, h
    (ax, ay, aw, ah), (bx, by, bw, bh) = middle(laptop), middle(m)
    dx, dy = (bx - ax) / (aw + bw), (by - ay) / (ah + bh)  # 0.5 when they touch
    if abs(dx) >= abs(dy):
        return "left" if dx < 0 else "right"
    return "above" if dy < 0 else "below"


def remember(settings, screens):
    """Add screens that have no saved choices yet, as they are now."""
    for m in screens:
        if m["key"] not in settings["screens"]:
            settings["screens"][m["key"]] = {
                "mode": f"{m['w']}x{m['h']}@{m['hz']}", "w": m["w"], "h": m["h"], "scale": m["scale"],
                "transform": m["transform"], "on": True, "place": place(m, screens)}
        # Added later, so older saved choices may lack them.
        for key, value in (("hdr", m["hdr"]), ("nits", NITS)):
            settings["screens"][m["key"]].setdefault(key, value)


def scales(m):
    """The ones that give whole pixels and leave a usable desktop."""
    short = min(m["w"], m["h"])
    fits = [s for s in SCALES if abs(m["w"] / s - round(m["w"] / s)) < 1e-6
            and abs(m["h"] / s - round(m["h"] / s)) < 1e-6 and 600 <= short / s <= 1800]
    return sorted({*fits, m["scale"]})


# --- trying out ---------------------------------------------------------------
def pending():
    """The time left to confirm, and the settings to go back to; or None."""
    try:
        with open(PENDING, encoding="utf-8") as f:
            p = json.load(f)
        return p if p["until"] > time.time() - 3 else None
    except (OSError, ValueError, KeyError):
        return None


def try_out(change):
    """Make a change that is undone after a while unless keep() is called."""
    settings, screens = load(), monitors()
    before = pending()
    if any(not m["laptop"] for m in screens):  # alone, the laptop says nothing about the layout
        settings["layout"] = layout(screens)
    remember(settings, screens)
    # Without saved choices, going back means how it is now.
    old = before["old"] if before else json.loads(json.dumps(
        {"layout": settings["layout"], "screens": settings["screens"]}))
    change(settings)
    until = time.time() + KEEP_SECONDS
    write(PENDING, json.dumps({"until": until, "old": old}))
    error = save_screens(settings)
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "guard"], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return error


def keep():
    if os.path.exists(PENDING):
        os.unlink(PENDING)


def go_back():
    p = pending()
    keep()
    if not p:
        return ""
    settings = load()
    settings.update(p["old"])
    return save_screens(settings)


def guard():
    """Waits in its own process, so that it works even if the tray or its screen is gone."""
    p = pending()
    if not p:
        return
    time.sleep(max(p["until"] - time.time(), 0))
    now = pending()
    if now and now["until"] == p["until"]:  # a newer change has its own guard
        go_back()


def set_nits(key, nits):
    """Brightness of normal content in HDR. Returns an error message or ""."""
    settings = load()
    if key not in settings["screens"]:
        return ""
    settings["screens"][key]["nits"] = nits
    return save_screens(settings)


# --- brightness ---------------------------------------------------------------
def light():
    """The laptop screen's brightness in percent, or None."""
    parts = out("brightnessctl", "-m", "-c", "backlight").strip().split("\n")[0].split(",")
    return round(int(parts[2]) * 100 / int(parts[4])) if len(parts) == 5 else None


def set_light(percent):
    subprocess.run(["brightnessctl", "-q", "-c", "backlight", "set", f"{max(percent, 1)}%"], check=False)


def ddc_ready():
    return bool(shutil.which("ddcutil"))


def ddc_buses():
    """{port: i2c bus} for monitors that can be controlled over the cable."""
    buses, bus = {}, None
    for line in out("ddcutil", "detect", "--brief", timeout=30).splitlines():
        if line.startswith("Invalid"):
            bus = None
        elif line.startswith("Display"):
            bus = ""
        found = re.search(r"/dev/i2c-(\d+)", line)
        if found and bus is not None:
            bus = found[1]
        found = re.search(r"DRM[ _]connector:\s+card\d+-(\S+)", line)
        if found and bus:
            buses[found[1]] = bus
    return buses


def ddc_read(bus):
    """{what: (value, highest)} for what this monitor supports."""
    values = {}
    for what, code in VCP.items():
        found = re.search(r"VCP \w+ C (\d+) (\d+)", out("ddcutil", "--bus", bus, "--brief", "getvcp", code))
        if found and int(found[2]):
            values[what] = (int(found[1]), int(found[2]))
    return values


def ddc_set(bus, what, value):
    try:
        return subprocess.run(["ddcutil", "--bus", bus, "--noverify", "setvcp", VCP[what], str(value)],
                              capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


# --- night light --------------------------------------------------------------
def kelvin(warmth):
    return 6500 - 40 * warmth


def is_night():
    hour = time.localtime().tm_hour
    return hour >= NIGHT_START or hour < NIGHT_END


def set_night(mode, warmth):
    """mode: off, on, or auto (evening to morning). Returns an error message or ""."""
    settings = load()
    settings["night"] = {"mode": mode, "warmth": warmth}
    try:
        save(settings)
        return start_night(settings["night"])
    except OSError as e:
        return f"Could not save: {e}"


def write_night(night):
    # hyprsunset gets a config of its own, so ~/.config/hypr/hyprsunset.conf stays as it is.
    warm = f"    temperature = {kelvin(night['warmth'])}\n"
    profiles = [(f"{NIGHT_END}:00", "    identity = true\n"), (f"{NIGHT_START}:00", warm)]
    if night["mode"] == "on":
        profiles = [("0:00", warm)]
    os.makedirs(NIGHT_CONFIG + "hypr", exist_ok=True)
    write(NIGHT_CONFIG + "hypr/hyprsunset.conf", "# Written by waybar/scripts/displays.py\n"
          + "".join(f"profile {{\n    time = {t}\n{body}}}\n" for t, body in profiles))


def start_night(night):
    out("systemctl", "--user", "stop", NIGHT_UNIT)
    out("systemctl", "--user", "reset-failed", NIGHT_UNIT)
    if night["mode"] == "off":
        return ""
    write_night(night)
    env = [f"--setenv={k}={os.environ[k]}" for k in ("WAYLAND_DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")
           if k in os.environ]
    r = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--unit=" + NIGHT_UNIT,
                        "--description=Night light (display tray)", *env,
                        f"--setenv=XDG_CONFIG_HOME={NIGHT_CONFIG}", "hyprsunset"],
                       capture_output=True, text=True)
    return r.stderr.strip() if r.returncode else ""


def show_warmth(warmth):
    """While the slider moves. set_night() saves it."""
    out("hyprctl", "hyprsunset", "temperature", str(kelvin(warmth)))


def main():
    if sys.argv[1:] == ["login"]:
        keep()  # nothing can be waiting for an answer now
        error = start_night(load()["night"])
        if error:
            sys.exit(error)
    elif sys.argv[1:] == ["guard"]:
        guard()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
