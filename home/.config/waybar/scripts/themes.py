#!/usr/bin/python3
"""Apply a colour theme to the whole desktop.  Usage: themes.py NAME

A theme is a file in ~/.config/waybar/themes holding @define-color lines. To add one,
copy a file there, rename it and change its colours. With "apps default" in it, other
apps keep their own stock look. With "skin FOLDER" the folder of that name there adds its own
styles, pictures and lock screen logo; skins() puts them in and takes them out again. It is applied to the bar and its
panels, notifications, power menu, app launcher, window borders, lock screen, cava,
Thunar, File Roller and other GTK apps, VSCodium, Hermes, and the login screen.
Brave and Firefox take their colours from the GTK theme by themselves (Brave: Appearance >
Use GTK; Firefox: waybar/firefox-theme/userChrome.css, linked into its profile).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys

import palette

CONFIG = os.path.expanduser("~/.config/")
THEMES = CONFIG + "waybar/themes"
BAR = CONFIG + "waybar/style.css"
LOGIN = CONFIG + "sddm-theme/arch-ascii/theme.conf.user"
LOGIN_INSTALLED = "/usr/share/sddm/themes/arch-ascii/theme.conf.user"
DATA = os.path.expanduser("~/.local/share/")
GTK_BASE = "/usr/share/themes/catppuccin-mocha-lavender-standard+default"
CODIUM_BASE = CONFIG + "waybar/vscodium-theme/base.json"
CODIUM = os.path.expanduser("~/.vscode-oss/extensions/pranjal.desktop-theme-*/themes/desktop.json")
HERMES = os.path.expanduser("~/.hermes")
CODIUM_STOCK = "/opt/vscodium-bin/resources/app/extensions/theme-defaults/themes/2026-dark.json"
SKIN = CONFIG + "waybar/skin"  # a link to the folder of the theme that is on, if it has one
SKIN_CSS = ((BAR, "bar"), (CONFIG + "swaync/style.css", "notifications"),
            (CONFIG + "wofi/style.css", "launcher"), (CONFIG + "wlogout/style.css", "power"))
SKIN_LOCK = CONFIG + "hypr/lockscreen/skin.conf"
SKIN_MARK = "\n\n/* From here on: the skin of this theme, put here by scripts/themes.py */\n"
GTK_NAMES = ("desktop-theme-a", "desktop-theme-b")
COLOR = re.compile(r"(@define-color\s+)([\w-]+)(\s+)([^;]+)(;)")
HEX = r"[0-9A-Fa-f]{6}"

# Files without @define-color lines: (pattern around the colour, theme colour).
HYPRLOCK = [(rf"(?m)(^\${name} = rgb\(){HEX}(\))", key) for name, key in (
    ("background", "background"), ("surface", "second-background"), ("text", "text"),
    ("borders", "borders"), ("focused", "focused"), ("focused2", "focused2"),
    ("green", "color1"), ("urgent", "urgent"))] + [
    (rf'(placeholder_text = <span foreground="##){HEX}(")', "borders")]
HYPRLAND = [(rf'(?m)(^\s*active_border = "rgba\(){HEX}(ff\)")', "frame")]
CAVA = [(rf"(?m)(^gradient_color_{n} = '#){HEX}(')", key) for n, key in (
    (3, "color1"), (4, "focused"), (5, "focused2"), (6, "borders"), (7, "urgent"),
    (8, "text"))]
ICON = rf'(<svg[^>]*? fill="#){HEX}(")'


def colors(path):
    try:
        with open(path, encoding="utf-8") as f:
            return {m[2]: m[4].strip() for m in COLOR.finditer(f.read())}
    except OSError:
        return {}


def themes():
    """[(name, colours)] of every theme file."""
    return [(os.path.basename(p)[:-4], colors(p)) for p in sorted(glob.glob(THEMES + "/*.css"))]


def current():
    """Name of the theme the bar has now, or None. Themes hold more colours than the bar."""
    now = colors(BAR)
    return next((n for n, c in themes()
                 if c and all(c.get(k, v) == v for k, v in now.items())), None)


def find(name):
    """The colours of a theme, or None. The one called camouflage is made fresh."""
    if name == "camouflage":
        import wallpaper
        picture = wallpaper.current()
        if picture:
            palette.save(picture)
    return dict(themes()).get(name)


def follow(picture):
    """Called for each new picture: keeps the camouflage theme in step with it.
    Returns the problems, or None if another theme is on."""
    if current() != "camouflage":
        return None
    try:
        return apply(palette.save(picture))
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return [f"Theme: {e}"]


def solid(value):
    """The bar is see-through but nothing else is, so drop any transparency."""
    m = re.match(r"rgba\((\d+),\s*(\d+),\s*(\d+)", value)
    return "#%02X%02X%02X" % tuple(map(int, m.groups())) if m else value


def write(path, old, new):
    if new != old:
        path = os.path.realpath(path)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(new)
        os.chmod(path + ".tmp", os.stat(path).st_mode)
        os.replace(path + ".tmp", path)


def recolor_css(path, theme):
    with open(path, encoding="utf-8") as f:
        old = f.read()
    write(path, old, COLOR.sub(
        lambda m: m[1] + m[2] + m[3] + theme.get(m[2], m[4]) + m[5], old))


def skin_file(name):
    """A file of the skin that is on, with its own folder filled in, or an empty text."""
    try:
        with open(f"{SKIN}/{name}", encoding="utf-8") as f:
            return f.read().replace("SKIN/", os.path.realpath(SKIN) + "/")
    except OSError:
        return ""


def skins(theme):
    """Put the skin of this theme in, after taking out the last one."""
    folder = f"{THEMES}/{theme['skin']}" if "skin" in theme else None
    if os.path.lexists(SKIN):
        os.unlink(SKIN)
    if folder:
        os.symlink(folder, SKIN)
    for path, name in SKIN_CSS:
        with open(path, encoding="utf-8") as f:
            old = f.read()
        extra = skin_file(name + ".css")
        write(path, old, old.split(SKIN_MARK)[0] + (SKIN_MARK + extra if extra else ""))
    with open(SKIN_LOCK, "w", encoding="utf-8") as f:  # hyprlock.conf always includes it
        f.write(skin_file("hyprlock.conf"))


def recolor(path, rules, theme):
    with open(path, encoding="utf-8") as f:
        old = f.read()
    new = old
    for pattern, key in rules:
        new, found = re.subn(pattern, lambda m, k=key: m[1] + theme[k][1:] + m[2], new)
        if not found:
            raise ValueError(f"no {key} colour found")
    write(path, old, new)


def logo_shades(theme):
    """Ten steps for the animated Arch logo: dim, through the accent, to the brightest."""
    def rgb(key):
        return [int(theme[key][i:i + 2], 16) for i in (1, 3, 5)]

    def mix(a, b, k):
        return [x + (y - x) * k for x, y in zip(a, b)]

    dark = mix(rgb("background"), rgb("borders"), 0.43)
    accent, text = rgb("focused"), rgb("text")
    if sum(accent) >= sum(text):  # an accent brighter than the text is itself the top
        steps = [mix(dark, accent, i / 9) for i in range(10)]
    else:
        steps = [mix(dark, accent, i / 6) for i in range(6)] + [
            mix(accent, text, i / 3) for i in range(4)]
    return ["#%02X%02X%02X" % tuple(round(v) for v in s) for s in steps]


def lock_logo(theme):
    logo = SKIN + "/mask.svg"
    subprocess.run([CONFIG + "hypr/lockscreen/make-frames.py", *logo_shades(theme),
                    theme["background"], *([logo] if os.path.exists(logo) else [])],
                   check=True, capture_output=True, timeout=30)


def login_screen(theme):
    text = "[General]\n" + "".join(f"{name}={theme[key]}\n" for name, key in (
        ("background", "background"), ("surface", "second-background"), ("text", "text"),
        ("borders", "borders"), ("frame", "frame"), ("accent", "focused2"),
        ("green", "color1"), ("urgent", "urgent")))
    text += "logo=" + " ".join(logo_shades(theme)) + "\n"
    with open(LOGIN, "w", encoding="utf-8") as f:
        f.write(text)
    if not os.access(LOGIN_INSTALLED, os.W_OK):
        raise ValueError("needs one setup step: sudo ~/.config/sddm-theme/install.sh")
    with open(LOGIN_INSTALLED, "w", encoding="utf-8") as f:
        f.write(text)


def mix(a, b, k):
    """The colour a share k of the way from a to b, all as #RRGGBB."""
    pairs = [(int(a[i:i + 2], 16), int(b[i:i + 2], 16)) for i in (1, 3, 5)]
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * k) for x, y in pairs)


def replace_colors(text, table):
    """Swap colours written as #rrggbb or rgba(r, g, b, a); other colours stay."""
    def triple(color):
        return ", ".join(str(int(color[i:i + 2], 16)) for i in (1, 3, 5))

    triples = {triple(old): triple(new) for old, new in table.items()}
    text = re.sub(r"#[0-9A-Fa-f]{6}\b", lambda m: table.get(m[0].lower(), m[0]), text)
    return re.sub(r"(rgba?\()(\d+, \d+, \d+)", lambda m: m[1] + triples.get(m[2], m[2]), text)


def gsetting(key, value=None):
    command = ["gsettings", "get" if value is None else "set", "org.gnome.desktop.interface", key]
    r = subprocess.run(command + ([value] if value else []), capture_output=True, text=True,
                       timeout=5, check=True)
    return r.stdout.strip().strip("'")


def gtk_table(theme):
    """What each colour of the Catppuccin theme becomes."""
    back, second, text = theme["background"], theme["second-background"], theme["text"]
    accent, white, black = theme["focused"], "#FFFFFF", "#000000"
    side = theme["launcher-background"]
    return {
        "#eff1f5": text, "#1e1e2e": back, "#181825": side, "#11111b": mix(side, black, 0.3),
        "#0b0b12": mix(side, black, 0.5), "#313244": second, "#282938": mix(back, second, 0.5),
        "#393947": mix(second, text, 0.06), "#b4befe": accent, "#bdc6fd": mix(accent, white, 0.12),
        "#d2d8fe": mix(accent, white, 0.4), "#e6eaff": mix(accent, white, 0.65),
        "#aab3f0": mix(accent, back, 0.07), "#8c93c6": mix(accent, back, 0.27),
        "#f38ba8": theme["urgent"], "#bb6d85": mix(theme["urgent"], back, 0.27),
        "#f9e2af": theme["focused2"], "#a6e3a1": theme["color1"],
    }


def gtk_copy(version, target, table, extra=""):
    """Put a recoloured copy of the theme for that GTK version in the target folder."""
    source = f"{GTK_BASE}/gtk-{version}"
    assets = target + "/assets"
    if os.path.islink(assets):
        os.unlink(assets)
    shutil.rmtree(assets, ignore_errors=True)
    shutil.copytree(source + "/assets", assets)
    for path in glob.glob(assets + "/*.svg"):
        with open(path, encoding="utf-8") as f:
            old = f.read()
        write(path, old, replace_colors(old, table))
    with open(source + "/gtk.css", encoding="utf-8") as f:
        css = replace_colors(f.read(), table) + extra
    for file in ("gtk.css", "gtk-dark.css"):
        path = f"{target}/{file}"
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            f.write(css)
        os.replace(path + ".tmp", path)  # replaces a link instead of writing through it


def stock(theme):
    """Whether this theme leaves other apps in their own colours."""
    return theme.get("apps") == "default"


def gtk4_apps(theme):
    """File Roller, Nautilus and other GTK 4 apps. They only read this when they start."""
    if stock(theme):
        for file in ("gtk.css", "gtk-dark.css"):
            path = f"{CONFIG}gtk-4.0/{file}"
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                f.write("/* Stock look, for the Arch theme. */\n")
            os.replace(path + ".tmp", path)
        return
    gtk_copy("4.0", CONFIG + "gtk-4.0", gtk_table(theme))


def contrast(a, b):
    def light(color):
        v = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

    low, high = sorted((light(a), light(b)))
    return (high + 0.05) / (low + 0.05)


def stock_codium(path):
    """VSCodium's own dark theme, with the files it builds on merged in."""
    with open(path, encoding="utf-8") as f:
        theme = json.load(f)
    if "include" in theme:
        base = stock_codium(os.path.join(os.path.dirname(path), theme.pop("include")))
        for key in ("colors", "semanticTokenColors"):
            theme[key] = {**base.get(key, {}), **theme.get(key, {})}
        theme["tokenColors"] = base.get("tokenColors", []) + theme.get("tokenColors", [])
        theme = {**base, **theme}
    theme["name"] = "Desktop"
    return theme


def vscodium(theme):
    """A recoloured copy of Catppuccin Mocha, in the small extension called Desktop theme.
    VSCodium reloads it by itself while it runs."""
    def store(data):
        for path in glob.glob(CODIUM):  # none if the extension isn't installed
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
            os.replace(path + ".tmp", path)

    if not glob.glob(CODIUM):
        return
    if stock(theme):
        store(stock_codium(CODIUM_STOCK))
        return
    back, second, text = theme["background"], theme["second-background"], theme["text"]
    side, borders = theme["launcher-background"], theme["borders"]

    def clear(color):
        """Code is small text, so lighten colours that are hard to read."""
        k = 0
        while contrast(mix(color, text, k), back) < 4.6 and k < 1:
            k += 0.05
        return mix(color, text, k)

    accent, second_accent = clear(theme["focused"]), clear(theme["focused2"])
    active, urgent = clear(theme["color1"]), clear(theme["urgent"])
    greys = {
        "#1e1e2e": back, "#181825": side, "#11111b": mix(side, "#000000", 0.3),
        "#0e0e16": mix(side, "#000000", 0.4), "#28283d": mix(back, second, 0.5),
        "#313244": second, "#45475a": mix(second, borders, 0.25), "#585b70": mix(second, borders, 0.5),
        "#686b84": mix(second, borders, 0.7), "#6c7086": mix(second, borders, 0.75),
        "#7f849c": mix(second, borders, 0.9), "#9399b2": clear(borders),
        "#a6adc8": mix(borders, text, 0.4), "#bac2de": mix(borders, text, 0.7), "#cdd6f4": text,
    }
    hues = {
        "#cba6f7": accent, "#dec7fa": mix(accent, "#FFFFFF", 0.35), "#b4befe": mix(accent, text, 0.5),
        "#89b4fa": second_accent, "#71a4f9": second_accent, "#74c7ec": mix(second_accent, text, 0.3),
        "#89dceb": mix(second_accent, text, 0.45), "#94e2d5": mix(active, second_accent, 0.5),
        "#a6e3a1": active, "#93dd8d": active, "#f9e2af": mix(second_accent, active, 0.3),
        "#fab387": mix(accent, urgent, 0.45), "#f38ba8": urgent, "#eba0ac": mix(urgent, text, 0.4),
        "#f5c2e7": mix(accent, text, 0.3), "#f2cdcd": mix(urgent, text, 0.65),
        "#f5e0dc": mix(accent, text, 0.7), "#3e5767": mix(back, second_accent, 0.3),
        "#5e3f53": mix(back, urgent, 0.3), "#a6738c": mix(back, urgent, 0.65),
    }

    def swap(value, table):
        old = json.dumps(value)
        return json.loads(re.sub(r"#[0-9A-Fa-f]{6}(?=(?:[0-9A-Fa-f]{2})?\")",
                                 lambda m: table.get(m[0].lower(), m[0]), old))

    # Where a colour has a meaning (added, removed, passed, terminal output), red and green
    # have to stay red and green.
    meaning = re.compile(r"terminal\.ansi|gitDecoration|diffEditor|editorGutter\.(added|deleted|modified)"
                         r"|minimapGutter|testing|charts\.|merge\.|debugIcon|gitlens")
    every = {**greys, **hues}
    with open(CODIUM_BASE, encoding="utf-8") as f:
        base = json.load(f)
    base["name"] = "Desktop"
    base["colors"] = {k: swap(v, greys if meaning.match(k) else every) for k, v in base["colors"].items()}
    base["tokenColors"] = [swap(t, greys if ".diff" in json.dumps(t.get("scope", "")) else every)
                           for t in base["tokenColors"]]
    base["semanticTokenColors"] = swap(base["semanticTokenColors"], every)
    store(base)


def hermes_skin(name):
    subprocess.run([HERMES + "/hermes-agent/.hermes/bin/hermes", "config", "set", "display.skin", name],
                   check=True, capture_output=True, timeout=20)


def hermes(theme):
    """A Hermes skin called desktop. Its app and terminal chat repaint when the file changes."""
    if not os.path.isdir(HERMES):
        return
    # Only swap between our skin and the stock one, and leave any other choice alone.
    paused = HERMES + "/skins/.desktop-paused"
    with open(HERMES + "/config.yaml", encoding="utf-8") as f:
        now = re.search(r"(?m)^  skin:\s*[\"']?([\w-]+)", f.read())
    now = now[1] if now else "default"
    if stock(theme):
        if now == "desktop":
            hermes_skin("default")
            open(paused, "w").close()
        return
    back, text, borders = theme["background"], theme["text"], theme["borders"]
    accent, second = theme["focused"], theme["focused2"]
    line = mix(theme["second-background"], borders, 0.3)
    skin = {
        "background": back, "ui_accent": accent, "banner_accent": accent, "banner_title": second,
        "ui_primary": second, "banner_text": text, "ui_text": text, "ui_label": second,
        "banner_dim": mix(borders, text, 0.15), "banner_border": line, "ui_border": line,
        # Good and bad keep their usual green and red, whatever the theme's own colours are.
        "ui_ok": "#8FC98A", "ui_warn": "#E8B765", "ui_error": theme["urgent"],
        "prompt": text, "input_rule": accent, "response_border": accent,
        "status_bar_bg": theme["launcher-background"], "status_bar_text": text,
        "status_bar_good": "#8FC98A", "status_bar_warn": "#E8B765",
        "status_bar_critical": theme["urgent"], "session_label": second, "session_border": line,
        "completion_menu_bg": theme["second-background"],
        "completion_menu_current_bg": theme["launcher-highlight"],
    }
    os.makedirs(HERMES + "/skins", exist_ok=True)
    path = HERMES + "/skins/desktop.yaml"
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write("# Written by waybar/scripts/themes.py on every theme change.\nname: desktop\n"
                "description: Follows the desktop colour theme\ncolors:\n"
                + "".join(f'  {k}: "{v}"\n' for k, v in skin.items()))
    os.replace(path + ".tmp", path)
    if os.path.exists(paused):
        if now == "default":
            hermes_skin("desktop")
        os.unlink(paused)


def gtk_apps(theme):
    """Thunar and other GTK 3 apps: a recoloured copy of the Catppuccin theme, and Adwaita's
    folder icons in the accent colour. Open apps only notice a change of name, so there
    are two copies that take turns."""
    name = GTK_NAMES[gsetting("icon-theme") == GTK_NAMES[0]]
    text, accent, white, black = theme["text"], theme["focused"], "#FFFFFF", "#000000"
    look = "Adwaita-dark" if stock(theme) else name
    target = f"{DATA}themes/{name}"
    shutil.rmtree(target, ignore_errors=True)
    # The original's light text can't be read on a bright accent.
    gtk_copy("3.0", target + "/gtk-3.0", gtk_table(theme), "\n"
             ".thunar .standard-view .view:selected, .thunar .standard-view .view:selected:focus,\n"
             ".thunar .standard-view.frame widget.view:selected "
             f"{{ color: {mix(theme['launcher-background'], black, 0.3)}; }}\n")

    folders = {"#438de6": mix(accent, black, 0.3), "#62a0ea": mix(accent, black, 0.15),
               "#a4caee": accent, "#afd4ff": mix(accent, white, 0.35),
               "#c0d5ea": mix(accent, white, 0.35)}
    if stock(theme):
        folders = {}  # Adwaita's own blue
    target = f"{DATA}icons/{name}"
    shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target + "/scalable/places")
    with open(target + "/index.theme", "w", encoding="utf-8") as f:
        f.write(f"[Icon Theme]\nName={name}\nInherits=Adwaita\nDirectories=scalable/places\n\n"
                "[scalable/places]\nContext=Places\nSize=128\nMinSize=8\nMaxSize=512\nType=Scalable\n")
    for path in glob.glob("/usr/share/icons/Adwaita/scalable/places/*.svg"):
        with open(path, encoding="utf-8") as f:
            icon = replace_colors(f.read(), folders)
        with open(f"{target}/scalable/places/{os.path.basename(path)}", "w", encoding="utf-8") as f:
            f.write(icon)

    # Adwaita only has these two as dark line icons, which vanish in Thunar's sidebar.
    for icon in ("go-home", "document-open-recent"):
        for path in glob.glob(f"/usr/share/icons/Adwaita/symbolic/*/{icon}-symbolic.svg")[:1]:
            with open(path, encoding="utf-8") as f:
                svg = re.sub(r"#[0-9A-Fa-f]{6}\b", text, f.read())
            with open(f"{target}/scalable/places/{icon}.svg", "w", encoding="utf-8") as f:
                f.write(svg)

    gsetting("gtk-theme", look)
    gsetting("icon-theme", name)
    path = CONFIG + "gtk-3.0/settings.ini"  # for apps that don't read gsettings
    with open(path, encoding="utf-8") as f:
        old = f.read()
    write(path, old, re.sub(r"(?m)^(gtk-(icon-)?theme-name=).*",
                            lambda m: m[1] + (name if m[2] else look), old))


def quiet(*command):
    try:
        subprocess.run(command, check=False, timeout=5, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        pass  # that app isn't running or installed


def apply(theme):
    """Recolour everything. Returns the problems as text; one doesn't stop the rest."""
    flat = {k: solid(v) for k, v in theme.items()}
    jobs = [
        ("Skin", lambda: skins(theme)),
        ("Bar", lambda: recolor_css(BAR, theme)),
        ("Notifications", lambda: recolor_css(CONFIG + "swaync/style.css", flat)),
        ("Power menu", lambda: recolor_css(CONFIG + "wlogout/style.css", flat)),
        ("App launcher", lambda: recolor_css(CONFIG + "wofi/style.css", flat)),
        ("Window borders", lambda: recolor(CONFIG + "hypr/hyprland.lua", HYPRLAND, flat)),
        ("Lock screen", lambda: recolor(CONFIG + "hypr/hyprlock.conf", HYPRLOCK, flat)),
        ("Lock screen logo", lambda: lock_logo(flat)),
        ("Cava", lambda: recolor(CONFIG + "cava/config", CAVA, flat)),
        ("GTK 3 apps", lambda: gtk_apps(flat)),
        ("GTK 4 apps", lambda: gtk4_apps(flat)),
        ("VSCodium", lambda: vscodium(flat)),
        ("Hermes", lambda: hermes(flat)),
        ("Login screen", lambda: login_screen(flat)),
    ] + [("Power menu icon", lambda p=p: recolor(
        p, [(ICON, "color1" if p.endswith("-hover.svg") else "text")], flat))
         for p in glob.glob(CONFIG + "wlogout/icons/*.svg")]
    problems = []
    for name, job in jobs:
        try:
            job()
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
            problems.append(f"{name}: {e}")
    quiet("hyprctl", "reload")
    quiet("swaync-client", "--reload-css", "--skip-wait")
    quiet("pkill", "-USR2", "-x", "cava")
    quiet("pkill", "-USR2", "-x", "waybar")
    return problems


if __name__ == "__main__":
    chosen = find(sys.argv[1]) if len(sys.argv) == 2 else None
    if not chosen:
        sys.exit("usage: themes.py " + "|".join(n for n, _ in themes()))
    sys.exit("\n".join(apply(chosen)) or 0)
