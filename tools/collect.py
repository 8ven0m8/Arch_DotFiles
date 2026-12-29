#!/usr/bin/env python3
"""Copy the live config into this repo.  Usage: tools/collect.py

Only what is listed here is copied, and personal bits (private links, monitor settings, home
folder paths) are taken out on the way. It stops if something private is still in there.
"""
import json
import os
import re
import shutil
import sys

HOME = os.path.expanduser("~")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = REPO + "/home"

COPY = """
.config/hypr/hyprland.lua
.config/hypr/hyprlock.conf
.config/hypr/hypridle.conf
.config/hypr/displays.lua
.config/hypr/lockscreen/frame.sh
.config/hypr/lockscreen/make-frames.py
.config/waybar/config
.config/waybar/style.css
.config/waybar/awake.json
.config/waybar/webcam.json
.config/waybar/worldclocks.json
.config/waybar/wallpaper.json
.config/waybar/scripts
.config/waybar/themes
.config/waybar/firefox-theme
.config/waybar/vscodium-theme
.config/waybar/camera-tuning
.config/swaync/config.json
.config/swaync/style.css
.config/wlogout/layout
.config/wlogout/style.css
.config/wlogout/icons
.config/wofi/config
.config/wofi/style.css
.config/kitty/kitty.conf
.config/cava/config
.config/fastfetch/config.jsonc
.config/fastfetch/phone.jsonc
.config/archfetch/logos.txt
.config/starship.toml
.config/sddm-theme
.config/gtk-3.0/settings.ini
.config/gtk-4.0/settings.ini
.config/Thunar/uca.xml
.config/systemd/user/webcam.service
.local/bin/archfetch
.local/share/dbus-1/services/org.freedesktop.FileManager1.service
""".split()
SKIP = shutil.ignore_patterns("*.bak*", "*.save", "*.tmp", "__pycache__", "*.pyc")
PRIVATE = re.compile(r"/home/(?!\$)\w+|affine|pranjalsapkota|@gmail|BEGIN [A-Z ]*PRIVATE KEY|gh[po]_\w{20}")


def cut(text, start, end, new=""):
    """Replace from start up to and including end. Both must be there."""
    a = text.index(start)
    b = text.index(end, a) + len(end)
    return text[:a] + new + text[b:]


def hyprland(text):
    text = cut(text, "--#####################\n\n--## RESEARCH LINKS", "\n\n--###############\n\n--## MONITORS",
               "--###############\n\n--## MONITORS")
    text = re.sub(r'hl\.monitor\(\{\n    output   = "eDP-1".*?\n\}\)\n\nhl\.monitor\(\{.*?\n\}\)\n',
                  '-- Every screen: its best mode, placed next to the others, with a fitting scale.\n'
                  'hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })\n',
                  text, count=1, flags=re.S)
    text = re.sub(r'hl\.bind\([^\n]*(commands\.txt|link1)[^\n]*\n\n', "", text)
    return text


def waybar(text):
    text = text.replace(HOME + "/", "~/")
    return re.sub(r'\n\s*"interface": "wlan0",', "", text)  # let Waybar find it


def wallpaper(text):
    s = json.loads(text)
    s["folders"] = [dict(f, path=f["path"].replace(HOME, "__HOME__")) for f in s["folders"] if f["theme"]]
    s["selected"] = "__HOME__/.config/backgrounds/Arch"
    return json.dumps(s, indent=2) + "\n"


CLEAN = {".config/hypr/hyprland.lua": hyprland, ".config/waybar/config": waybar,
         ".config/waybar/wallpaper.json": wallpaper}


def main():
    shutil.rmtree(TARGET, ignore_errors=True)
    for name in COPY:
        source, target = f"{HOME}/{name}", f"{TARGET}/{name}"
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if os.path.isdir(source):
            shutil.copytree(source, target, ignore=SKIP)
        else:
            shutil.copy2(source, target)
    for name, clean in CLEAN.items():
        path = f"{TARGET}/{name}"
        with open(path, encoding="utf-8") as f:
            text = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(clean(text))

    found = []
    for folder, _dirs, files in os.walk(TARGET):
        for file in files:
            path = os.path.join(folder, file)
            with open(path, "rb") as f:
                text = f.read().decode("utf-8", "ignore")
            found += [f"{os.path.relpath(path, REPO)}: {m[0]}" for m in PRIVATE.finditer(text)]
    if found:
        sys.exit("Private data, don't commit this:\n" + "\n".join(found))
    print("Copied. Look at 'git diff' before you commit.")


if __name__ == "__main__":
    main()
