#!/usr/bin/env python3
"""Copy the live config into this repo.  Usage: tools/collect.py

Only what is listed here is copied, and personal bits (private links, monitor settings, home
folder paths) are taken out on the way. The colours are always saved as the Arch theme, so that
switching themes isn't a change. It stops if something private is still in there.
"""
import importlib.util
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
.config/hypr/switcher.lua
.config/hypr/lockscreen/frame.sh
.config/hypr/lockscreen/make-frames.py
.config/hypr/lockscreen/skin.conf
.config/waybar/config
.config/waybar/style.css
.config/waybar/awake.json
.config/waybar/webcam.json
.config/waybar/worldclocks.json
.config/waybar/wallpaper.json
.config/waybar/scripts
.config/waybar/icons
.config/waybar/sides
.config/waybar/swipe/swipe.c
.config/waybar/swipe/icons.c
.config/waybar/swipe/bar.h
.config/waybar/swipe/waybar_cffi_module.h
.config/waybar/swipe/install.sh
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
.config/systemd/user/swaync.service.d/icons.conf
.local/bin/archfetch
.local/share/fonts/BleachIcons.ttf
.local/share/fonts/BleachNumerals.ttf
.local/share/fonts/PirateIcons.ttf
.local/share/fonts/PirateLetters.ttf
.local/share/fonts/NinjaIcons.ttf
.local/share/fonts/NinjaLetters.ttf
.local/share/fonts/NinjaSigns.ttf
.local/share/dbus-1/services/org.freedesktop.FileManager1.service
.local/share/icons/hicolor/scalable/apps/kitty.svg
.local/share/icons/hicolor/256x256/apps/kitty.png
.local/share/icons/hicolor/scalable/apps/org.xfce.thunar.svg
.local/share/icons/hicolor/256x256/apps/org.xfce.thunar.png
.local/share/icons/hicolor/16x16/apps/org.xfce.thunar.png
.local/share/icons/hicolor/48x48/apps/org.xfce.thunar.png
.local/share/icons/hicolor/128x128/apps/org.xfce.thunar.png
""".split()
SKIP = shutil.ignore_patterns("*.bak*", "*.save", "*.tmp", "__pycache__", "*.pyc")
PRIVATE = re.compile(
    r"/home/(?!\$)\w+|affine|pranjalsapkota|@gmail|BEGIN [A-Z ]*PRIVATE KEY|gh[po]_\w{20}|sk-\w{16}"
    r"|(?i:password|passwd|token|secret|api_?key|psk)[\"']?\s*[=:]\s*[\"'][^\"'\s]{8,}[\"']")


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


def arch_colors():
    """Recolour the copy, with the copy's own themes.py. The live desktop isn't touched."""
    os.environ["HOME"] = TARGET  # themes.py finds all its files from here
    sys.dont_write_bytecode = True
    sys.path.insert(0, TARGET + "/.config/waybar/scripts")  # for the modules it uses
    spec = importlib.util.spec_from_file_location("themes", TARGET + "/.config/waybar/scripts/themes.py")
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    assert t.CONFIG.startswith(TARGET)
    t.LOGIN_INSTALLED = os.devnull  # not the real login screen
    import barside
    assert barside.CONFIG.startswith(TARGET)
    barside.write("top")  # wherever my own bar is right now
    import awake
    assert awake.HYPRIDLE.startswith(TARGET)
    awake.write(awake.HYPRIDLE, awake.hypridle_conf(awake.load()))  # without server mode, if that is on
    theme = dict(t.themes())["arch"]
    # This one is remade from each wallpaper, so a copy of Arch stands in for it.
    with open(t.THEMES + "/camouflage.css", "w", encoding="utf-8") as f:
        f.write("/* Made by scripts/palette.py from the picture on screen. */\n"
                + "".join(f"@define-color {k} {v};\n" for k, v in theme.items() if k != "apps"))
    flat = {k: t.solid(v) for k, v in theme.items()}
    t.skins(theme)  # takes out the extra styles of a theme like Bleach
    t.recolor_css(t.BAR, theme)
    for name in ("swaync", "wlogout", "wofi"):
        t.recolor_css(f"{t.CONFIG}{name}/style.css", flat)
    t.recolor(t.CONFIG + "hypr/hyprland.lua", t.HYPRLAND, flat)
    t.recolor(t.CONFIG + "hypr/hyprlock.conf", t.HYPRLOCK, flat)
    t.recolor(t.CONFIG + "cava/config", t.CAVA, flat)
    for icon in os.listdir(t.CONFIG + "wlogout/icons"):
        t.recolor(t.CONFIG + "wlogout/icons/" + icon,
                  [(t.ICON, "color1" if icon.endswith("-hover.svg") else "text")], flat)
    t.login_screen(flat)
    path = t.CONFIG + "gtk-3.0/settings.ini"
    with open(path, encoding="utf-8") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8") as f:
        f.write(re.sub(r"(?m)^(gtk-(?:icon-)?theme-name=).*", r"\1desktop-theme-a", text))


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
    arch_colors()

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
