"""Cheat sheet for traymenu.py: every shortcut, and the notes in ~/Desktop/commands.txt.

Shortcuts come from Hyprland itself. In hyprland.lua, give a bind
{ description = "Group|What it does" }; without one it is listed under Other. The notes
are read up to the Root Cleanup heading. Click a note to copy it.
"""
import json
import os
import re
import subprocess

from gi.repository import Gdk, GLib, Gtk, Pango

from traymenu import Panel, button, key_hints, label

NOTES = os.path.expanduser("~/Desktop/commands.txt")
STOP = re.compile(r"root cleanup", re.I)
SECRET = re.compile(r"\b(gh[pousr]_|github_pat_|sk-)\S+")
COLUMNS, COLUMN_WIDTH = 3, 390  # refresh() below cuts the list in three
MODS = ((64, "Super"), (4, "Ctrl"), (8, "Alt"), (1, "Shift"))
KEYS = {"slash": "/", "mouse:272": "left drag", "mouse:273": "right drag", "mouse_down": "scroll",
        "mouse_up": "scroll", "PRINT": "Print", "XF86AudioRaiseVolume": "Vol +",
        "XF86AudioLowerVolume": "Vol −", "XF86AudioMute": "Mute", "XF86AudioMicMute": "Mic mute",
        "XF86MonBrightnessUp": "Bright +", "XF86MonBrightnessDown": "Bright −",
        "XF86AudioNext": "Next", "XF86AudioPrev": "Previous", "XF86AudioPlay": "Play",
        "XF86AudioPause": "Pause"}
ORDER = ("Apps", "Windows", "Workspaces", "Screenshots", "Look", "System", "Media keys", "Other")
BAR = [("Arch logo", "App launcher"), ("Eye", "Keep awake on or off"), ("Webcam", "On or off"), ("Capture", "Record or stop"),
       ("Tailscale", "Connect or disconnect"),
       ("Wallpaper name", "Next picture"), ("Sound", "Mute"), ("Clock", "12 or 24 hours"),
       ("Bluetooth", "On or off"), ("Battery", "Power menu"), ("Bell", "Do not disturb")]


def key_names(keys):
    """Several keys that do the same thing, written short."""
    if len(keys) == 10 and all(k.isdigit() for k in keys):
        return "1 to 0"
    if set(keys) == {"left", "right", "up", "down"}:
        return "arrows"
    names = [KEYS.get(k, k.upper() if len(k) == 1 else k) for k in keys]
    return " / ".join(dict.fromkeys(names))


def shortcuts():
    """{group: [(keys, what)]}"""
    out = subprocess.run(["hyprctl", "binds", "-j"], capture_output=True, text=True, timeout=5).stdout
    same = {}  # (modifiers, description) -> keys
    for b in json.loads(out):
        if b["key"].startswith("switch:"):
            continue  # the lid is no key
        what = b["description"] or f"Other|{b['key']} (no description)"
        same.setdefault((b["modmask"], what), []).append(b["key"])
    groups = {}
    for (mask, what), keys in same.items():
        group, _, text = what.rpartition("|")
        mods = [name for bit, name in MODS if mask & bit]
        groups.setdefault(group or "Other", []).append((" + ".join(mods + [key_names(keys)]), text))
    return {g: groups[g] for g in sorted(groups, key=lambda g: ORDER.index(g) if g in ORDER else 99)}


def notes():
    """[(heading, [(name or "", text)])] from the notes file, without its last part."""
    try:
        with open(NOTES, encoding="utf-8") as f:
            lines = f.read().split("\n")
    except OSError:
        return []
    found = []
    for i, line in enumerate(lines):
        line = line.strip()
        if re.match(r"#{2,}", line):
            if STOP.search(line):
                break
            found.append((line.strip("# "), []))
        elif line and found:
            if line.startswith("|"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                below = lines[i + 1] if i + 1 < len(lines) else ""
                if set(line) <= set("|-: ") or re.match(r"\s*\|[\s:-]+\|", below):
                    continue  # the line under the titles, and the titles
                found[-1][1].append((cells[0], cells[-1].strip("`'")))
            else:
                found[-1][1].append(("", line))
    return [(h, rows) for h, rows in found if rows]


class KeysPanel(Panel):
    title = "\U000f030c  Cheat sheet"
    side = "center"
    has_scan = False
    has_switch = False
    footer = "\U000f03eb  Edit my notes"
    settings_cmd = ["kitty", "-e", "nano", NOTES]
    max_height = 700

    def __init__(self):
        super().__init__()
        screen = Gdk.Display.get_default()
        heights = [screen.get_monitor(i).get_geometry().height for i in range(screen.get_n_monitors())]
        self.scroll.set_max_content_height(min(heights) - 230)
        self.scroll.set_min_content_height(min(heights) - 230)  # so it doesn't jump while searching
        self.search = Gtk.Entry(placeholder_text="Search, e.g. wallpaper or bluetooth")
        self.search.connect("changed", lambda *_: self._refresh())
        card = self.revealer.get_child().get_child()
        card.pack_start(self.search, False, False, 4)
        card.reorder_child(self.search, 2)
        hints = key_hints(("Super+/", "open"), ("↑↓", "scroll"), ("click", "copy a note"), ("Esc", "close"))
        card.pack_start(hints, False, False, 0)
        try:
            self.keys = shortcuts()
        except (OSError, ValueError, subprocess.SubprocessError):
            self.keys = {}
        self.keys["Right-click on the bar"] = BAR
        self.notes = notes()
        self._refresh()
        GLib.idle_add(lambda: (self.search.grab_focus(), False)[1])

    def refresh(self):
        words = self.search.get_text().lower().split()

        def match(*texts):
            return all(w in " ".join(texts).lower() for w in words)

        blocks = []  # (heading, rows, is a note)
        for source, note in ((self.keys.items(), False), (self.notes, True)):
            for heading, rows in source:
                rows = [r for r in rows if match(heading, *r)]
                if rows:
                    blocks.append((heading, rows, note))
        if not blocks:
            self.section("Nothing found")
            return
        columns = Gtk.Box(spacing=24, homogeneous=True)
        boxes = [Gtk.Box(orientation=Gtk.Orientation.VERTICAL) for _ in range(COLUMNS)]
        for box in boxes:
            box.set_size_request(COLUMN_WIDTH, -1)
            columns.pack_start(box, True, True, 0)

        def height(block):  # roughly, in lines
            return 1.6 + sum(1 + len(text) // (30 if name else 48) for name, text in block[1])

        # Keep the order, and cut it where the tallest column is as short as possible.
        cuts = min(((a, b) for a in range(len(blocks) + 1) for b in range(a, len(blocks) + 1)),
                   key=lambda c: max(sum(map(height, part)) for part in
                                     (blocks[:c[0]], blocks[c[0]:c[1]], blocks[c[1]:])))
        for i, block in enumerate(blocks):
            self.add_block(boxes[(i >= cuts[0]) + (i >= cuts[1])], *block)
        self.list.pack_start(columns, False, False, 0)

    def add_block(self, box, heading, rows, note):
        title = label(heading, "title")
        title.set_margin_top(8)
        title.set_margin_start(8)
        box.pack_start(title, False, False, 3)
        for name, text in rows:
            line = Gtk.Box(spacing=10)
            shown = SECRET.sub(lambda m: m[1] + "•" * 8 + "  (click to copy)", text)
            if name:
                left = label(name, "dim" if note else "key")
                left.set_size_request(130 if note else 165, -1)
                left.set_valign(Gtk.Align.START)
                line.pack_start(left, False, False, 0)
            right = label(shown, expand=True)
            right.set_ellipsize(Pango.EllipsizeMode.NONE)
            right.set_line_wrap(True)
            right.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            right.set_max_width_chars(20)
            line.pack_start(right, True, True, 0)
            if note:
                b = Gtk.Button()
                b.set_can_focus(False)
                b.get_style_context().add_class("small")
                b.add(line)
                b.connect("clicked", lambda _b, t=text: self.copy(t))
                box.pack_start(b, False, False, 0)
            else:
                line.set_margin_start(8)
                box.pack_start(line, False, False, 2)

    def copy(self, text):
        text = re.sub(r"^\d+\)\s*", "", text)  # the number of a step
        secret = bool(SECRET.search(text))
        # Marked as sensitive, so the clipboard history doesn't keep it.
        command = ["wl-copy"] + (["--sensitive"] if secret else [])
        try:
            subprocess.run(command, input=text, text=True, timeout=3, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            self.say("Could not copy it", error=True)
            return
        self.say("Copied the token" if secret else "Copied: " + text)

    def on_key(self, w, event):
        if event.keyval == Gdk.KEY_Escape and self.search.get_text():
            self.search.set_text("")
            return True
        step = {Gdk.KEY_Down: 60, Gdk.KEY_Up: -60, Gdk.KEY_Page_Down: 500, Gdk.KEY_Page_Up: -500}.get(event.keyval)
        if step:
            place = self.scroll.get_vadjustment()
            place.set_value(place.get_value() + step)
            return True
        return super().on_key(w, event)
