#!/usr/bin/python3
"""Remember the bar clock's 12 or 24-hour choice.

Waybar itself flips between "format" and "format-alt" on a right click, but forgets it when it
reloads. This runs on the same click and swaps the two in the config, so the choice stays.
"""
import os
import re

CONFIG = os.path.realpath(os.path.expanduser("~/.config/waybar/config"))
CLOCK = re.compile(r'("clock": \{.*?"format": ")([^"]*)(".*?"format-alt": ")([^"]*)(")', re.S)


def is_24():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            found = CLOCK.search(f.read())
    except OSError:
        return False
    return bool(found) and "%H" in found[2]


def swap():
    with open(CONFIG, encoding="utf-8") as f:
        old = f.read()
    new, found = CLOCK.subn(lambda m: m[1] + m[4] + m[3] + m[2] + m[5], old, count=1)
    if found:
        with open(CONFIG + ".tmp", "w", encoding="utf-8") as f:
            f.write(new)
        os.chmod(CONFIG + ".tmp", os.stat(CONFIG).st_mode)
        os.replace(CONFIG + ".tmp", CONFIG)


if __name__ == "__main__":
    swap()
