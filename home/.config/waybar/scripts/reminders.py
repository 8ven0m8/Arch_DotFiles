#!/usr/bin/python3
"""A notification ten minutes before each calendar event. Started by hyprland.lua.

It reads the calendars every five minutes with events.py. All-day events have no time to
remind of, so they are left out. Do not disturb keeps it quiet, like any notification.
"""
import fcntl
import json
import os
import subprocess
import time
from datetime import datetime

import clock_format

MINUTES = 10
LATE = 300  # seconds after the start when a reminder still makes sense, say after waking up
READ_EVERY, LOOK_EVERY = 300, 15
EVENTS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "events.py")
RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SENT = RUN + "/waybar-reminders.json"  # so that a restart doesn't repeat them


def read_events():
    """The events of today and tomorrow, or None if that didn't work."""
    try:
        out = subprocess.run([EVENTS, "0", "1"], capture_output=True, text=True, timeout=40, check=True).stdout
        return json.loads(out)["events"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return None


def load_sent():
    try:
        with open(SENT, encoding="utf-8") as f:
            return {(title, start) for title, start in json.load(f)}
    except (OSError, ValueError, TypeError):
        return set()


def remind(event, now):
    """True if the notification was sent."""
    start = datetime.fromtimestamp(event["start"])
    at = start.strftime("%H:%M") if clock_format.is_24() else start.strftime("%I:%M %p").lstrip("0")
    minutes = round((event["start"] - now) / 60)
    when = f"In {minutes} minute{'s' if minutes > 1 else ''}, at {at}" if minutes > 0 else f"Now, {at}"
    try:
        return subprocess.run(["notify-send", "-a", "Calendar", "-t", "30000", "--", event["title"], when],
                              timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def main():
    lock = open(SENT + ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # already running
    events, sent, last_read = [], load_sent(), 0
    while True:
        now = time.time()
        if not 0 <= now - last_read < READ_EVERY:
            new = read_events()
            events = events if new is None else new
            last_read = now = time.time()
        for e in events:
            key = (e["title"], e["start"])
            if (not e["whole_day"] and key not in sent
                    and e["start"] - MINUTES * 60 <= now < e["start"] + LATE and remind(e, now)):
                sent = {k for k in sent if k[1] > now - 86400} | {key}
                with open(SENT, "w", encoding="utf-8") as f:
                    json.dump(sorted(sent), f)
        time.sleep(LOOK_EVERY)


if __name__ == "__main__":
    main()
