#!/usr/bin/python3
"""Tailscale for the bar and its tray.

  tailscale.py icon      the state for the bar, as JSON
  tailscale.py toggle    connect or disconnect
  tailscale.py watch     a notification when a device connects or disconnects, and the bar
                         is told about changes (started by hyprland.lua)

Tailscale takes changes only from root, or from the user that is set as its operator.
"""
import fcntl
import getpass
import json
import os
import subprocess
import sys
import time

CHECK_EVERY = 10  # seconds; a change counts once two checks in a row agree


def output(*args):
    try:
        return subprocess.run(["tailscale", *args], capture_output=True, text=True, timeout=4).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def read_json(*args):
    try:
        return json.loads(output(*args))
    except ValueError:
        return None


def status(peers=True):
    """What 'tailscale status' knows, or {} if the service isn't running."""
    return read_json("status", "--json", f"--peers={str(peers).lower()}") or {}


def prefs():
    return read_json("debug", "prefs") or {}


def name_of(peer):
    return peer.get("DNSName", "").split(".")[0] or peer.get("HostName") or "unnamed"


def is_operator(p):
    return p.get("OperatorUser") == getpass.getuser()


def power(on):
    """The arguments that connect or disconnect. 'up' waits forever if something is wrong."""
    return ["timeout", "20", "tailscale", "up" if on else "down"]


def refresh_bar():
    subprocess.run(["pkill", "-RTMIN+13", "-x", "waybar"], check=False)


def icon():
    state = status(peers=False).get("BackendState")
    look = "off"
    if state == "Running":
        look = "exit" if prefs().get("ExitNodeID") else "on"
    elif state in ("NeedsLogin", "NeedsMachineAuth"):
        look = "attention"
    print(json.dumps({"text": " ", "class": look}))  # the logo is a picture in style.css


def toggle():
    state = status(peers=False).get("BackendState")
    if state not in ("Running", "Stopped"):
        subprocess.run(["notify-send", "-a", "Tailscale", "Tailscale isn't ready",
                        "Click its icon to see what it needs"], check=False)
        return
    command = power(state != "Running")
    if not is_operator(prefs()):
        command.insert(0, "pkexec")
    r = subprocess.run(command, capture_output=True, text=True)
    if r.returncode and r.returncode != 126:  # 126: the password prompt was closed
        subprocess.run(["notify-send", "-a", "Tailscale", "--", "Tailscale didn't change",
                        r.stderr.strip()[:200]], check=False)
    refresh_bar()


def devices(s):
    """{id: (name, online)} of the other devices, or None while this one isn't connected."""
    if s.get("BackendState") != "Running":
        return None
    return {key: (name_of(p), bool(p.get("Online"))) for key, p in (s.get("Peer") or {}).items()
            if not (p.get("Location") or {}).get("Country")}  # not Mullvad's servers


def watch():
    lock = open(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}") + "/waybar-tailscale.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # already running
    known, before, checked, shown = None, None, time.time(), None
    while True:
        s = status()
        look = s.get("BackendState"), bool(s.get("ExitNodeStatus"))
        if look != shown:  # the bar hardly looks by itself
            refresh_bar()
            shown = look
        now = devices(s)
        # After a pause (sleep, or being disconnected) start afresh, without old news.
        if now is None or time.time() - checked > 4 * CHECK_EVERY:
            known = before = None
        checked = time.time()
        if now is not None and before is not None:
            settled = {k: v for k, v in now.items() if k in before and before[k][1] == v[1]}
            if known is None:
                known = {k: online for k, (_name, online) in now.items()}
            for key, (name, online) in settled.items():
                if known.get(key, False) != online:
                    subprocess.run(["notify-send", "-a", "Tailscale", "--", name,
                                    "Connected to Tailscale" if online else "Disconnected from Tailscale"],
                                   check=False)
                known[key] = online
        before = now
        time.sleep(CHECK_EVERY)


if __name__ == "__main__":
    if sys.argv[1:] == ["icon"]:
        icon()
    elif sys.argv[1:] == ["toggle"]:
        toggle()
    elif sys.argv[1:] == ["watch"]:
        watch()
    else:
        sys.exit(__doc__)
