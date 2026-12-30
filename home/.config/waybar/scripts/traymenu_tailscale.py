"""Tailscale panel for traymenu.py: devices, exit nodes, accounts and options."""
import getpass
import os
import subprocess
from datetime import datetime, timezone

from gi.repository import Gio, GLib, Gtk

import tailscale
from tailscale import name_of
from traymenu import KeyPanel, button, label

LOGO = os.path.expanduser("~/.config/waybar/icons/tailscale-symbolic.svg")
SYSTEMS = {"android": "\U000f011c", "ios": "\U000f011c", "macos": "\U000f0322", "windows": "\U000f0322",
           "linux": "\U000f0322", "tvos": "\U000f0502"}
OPTIONS = (("CorpDNS", "accept-dns", "Use Tailscale DNS"),
           ("RouteAll", "accept-routes", "Use subnet routes"),
           ("ShieldsUp", "shields-up", "Block incoming connections"))
LAN = ("ExitNodeAllowLANAccess", "exit-node-allow-lan-access", "Reach the local network too")


def address(peer):
    return (peer.get("TailscaleIPs") or [""])[0]


def last_seen(peer):
    if peer.get("Online"):
        return "online"
    try:
        seen = datetime.fromisoformat(peer["LastSeen"].replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return "offline"
    if seen.year < 2000:
        return "offline"
    minutes = max(int((datetime.now(timezone.utc) - seen).total_seconds() / 60), 1)
    for size, unit in ((1440, "d"), (60, "h"), (1, "min")):
        if minutes >= size:
            return f"{minutes // size} {unit} ago"


def exit_nodes(peers):
    """[(name, address, online, in use)]. Of Mullvad's many servers, the best of each country."""
    own, countries = [], {}
    for p in peers:
        if not p.get("ExitNodeOption"):
            continue
        place = p.get("Location") or {}
        country = place.get("Country")
        if not country:
            own.append((name_of(p), address(p), p.get("Online", False), p.get("ExitNode", False)))
            continue
        rank = (p.get("ExitNode", False), p.get("Online", False), place.get("Priority", 0))
        if country not in countries or rank > countries[country][0]:
            countries[country] = rank, (country, address(p), rank[1], rank[0])
    return sorted(own) + [countries[c][1] for c in sorted(countries)]


def accounts():
    """[(id, name, in use)], only readable for the operator."""
    found = []
    for a in tailscale.read_json("switch", "--list", "--json") or []:
        a = {k.lower(): v for k, v in a.items()} if isinstance(a, dict) else {}
        if a.get("id"):
            found.append((a["id"], a.get("nickname") or a.get("account") or a.get("tailnet") or a["id"],
                          bool(a.get("selected"))))
    return found


class TailscalePanel(KeyPanel):
    title = "Tailscale"
    side = "left"
    has_scan = False
    footer = "\U000f03cc  Admin console"
    settings_cmd = ["xdg-open", "https://login.tailscale.com/admin/machines"]

    def __init__(self):
        super().__init__()
        self.busy = False
        self.accounts = None
        head = self.revealer.get_child().get_child().get_children()[0]
        logo = Gtk.Image.new_from_gicon(Gio.FileIcon.new(Gio.File.new_for_path(LOGO)), Gtk.IconSize.MENU)
        logo.set_pixel_size(16)
        logo.get_style_context().add_class("logo")
        logo.set_margin_start(6)
        head.pack_start(logo, False, False, 0)
        head.reorder_child(logo, 0)
        self._refresh()
        GLib.timeout_add_seconds(3, lambda: (self.queue_refresh(), True)[1])
        GLib.idle_add(self.focus_start)

    # --- state ------------------------------------------------------------
    def read(self):
        s, p = tailscale.status(), tailscale.prefs()
        operator = tailscale.is_operator(p)
        if operator and self.accounts is None:
            self.accounts = accounts()
        peers = list((s.get("Peer") or {}).values())
        me = s.get("Self") or {}
        return {
            "state": s.get("BackendState"), "health": s.get("Health") or [], "operator": operator,
            "me": (name_of(me), address(me)),
            "peers": sorted(((name_of(q), address(q), last_seen(q), q.get("OS", "").lower()) for q in peers
                             if not (q.get("Location") or {}).get("Country")),
                            key=lambda q: (q[2] != "online", q[0])),
            "exits": exit_nodes(peers), "exit": bool(p.get("ExitNodeID")),
            "options": {o[0]: bool(p.get(o[0])) for o in (*OPTIONS, LAN)},
        }

    def structure(self, d):
        return repr(d), self.accounts

    def values(self, d):
        return {}

    # --- layout -----------------------------------------------------------
    def build(self, d):
        state = d["state"]
        self.set_switch(state in ("Running", "Starting"))
        self.switch.set_sensitive(state in ("Running", "Starting", "Stopped"))
        if not state or state == "NoState":
            self.section("The Tailscale service isn't running")
            self.row("\U000f040a", "Start it", "", lambda: self.root("exec systemctl start tailscaled"))
            return
        if state == "NeedsLogin":
            self.section("This computer isn't signed in")
            self.row("\U000f0342", "Sign in", "opens a terminal", self.sign_in)
            return
        if state == "NeedsMachineAuth":
            self.section("An admin has to approve this computer")
            return
        if state == "Running":
            self.section("This computer")
            name, ip = d["me"]
            self.row("\U000f0322", name, ip, lambda: self.copy(name, ip), active=True)
            for text in d["health"]:
                w = label("\U000f0026  " + text, "error")
                w.set_line_wrap(True)
                w.set_max_width_chars(38)
                w.set_ellipsize(0)
                self.list.pack_start(w, False, False, 2)
            self.section("Devices  ·  click to copy the address" if d["peers"] else "No other devices yet")
            for name, ip, seen, system in d["peers"]:
                self.row(SYSTEMS.get(system, "\U000f0322"), name, seen, lambda n=name, i=ip: self.copy(n, i),
                         active=seen == "online")
            self.build_exits(d)
        else:
            self.section("Disconnected" if state == "Stopped" else "Connecting…")

        if self.accounts and len(self.accounts) > 1:
            self.section("Account")
            for key, name, used in self.accounts:
                self.row("\U000f0004", name, "in use" if used else "",
                         lambda k=key, u=used: u or self.switch_account(k), active=used)
        self.section("Options")
        for option in OPTIONS + ((LAN,) if d["exit"] else ()):
            self.check(d, *option)
        if not d["operator"]:
            self.row("\U000f0306", "Stop asking for my password", "",
                     lambda: self.change("set", "--operator=" + getpass.getuser()))

    def build_exits(self, d):
        if not d["exits"] and not d["exit"]:
            self.section("Exit node: none of your devices offers one")
            return
        self.section("Exit node")
        self.row("\U000f0a48", "None", "" if d["exit"] else "in use",
                 lambda: self.change("set", "--exit-node="), active=not d["exit"])
        for name, ip, online, used in d["exits"]:
            self.row("\U000f059f", name, "in use" if used else "" if online else "offline",
                     lambda i=ip: self.change("set", "--exit-node=" + i), active=used)

    def check(self, d, key, flag, text):
        on = d["options"][key]
        self.row("\U000f0132" if on else "\U000f0131", text, "",
                 lambda: self.change("set", f"--{flag}={str(not on).lower()}"), active=on)

    # --- actions ----------------------------------------------------------
    def copy(self, name, ip):
        try:
            subprocess.run(["wl-copy", ip], timeout=3, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            self.say("Could not copy it", error=True)
            return
        self.say(f"Copied {ip} ({name})")

    def set_power(self, on):
        self.run(tailscale.power(on), "Connecting…" if on else "Disconnecting…")

    def change(self, *args):
        self.run(["timeout", "20", "tailscale", *args], "")

    def switch_account(self, key):
        self.accounts = None
        self.change("switch", key)

    def run(self, command, text):
        """As this user if Tailscale allows that, else with the password prompt."""
        if self.busy:
            return
        self.say(text)
        if not self.data["operator"]:
            self.root('exec "$@"', *command)
            return
        self.busy = True
        try:
            proc = Gio.Subprocess.new(command, Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_PIPE)
        except GLib.Error as e:
            self.finished(-1, e.message)
            return

        def done(p, res):
            _ok, _out, err = p.communicate_utf8_finish(res)
            self.finished(p.get_exit_status() if p.get_if_exited() else -1, (err or "").strip())
        proc.communicate_utf8_async(None, None, done)

    def root(self, script, *args):
        self.busy = True
        self.as_root(script, args, self.finished)

    def finished(self, code, error):
        self.busy = False
        if code == 126:
            self.say("Cancelled, nothing changed")
        elif code == 124:
            self.say("It took too long. Is the internet working?", error=True)
        else:
            self.say((error or "That didn't work") if code else "", error=bool(code))
        tailscale.refresh_bar()
        self.shape = object()  # rebuild, so the switch shows what is true
        self.queue_refresh()

    def sign_in(self):
        self.settings_cmd = ["kitty", "--hold", "sh", "-c", "sudo tailscale login"]
        self.open_settings()
