"""Snapcast card beside the sound panel: the devices that play along, each with its own volume.

It comes out while Snapcast is on (snapsync). Talks to the server on this laptop.
"""
import json
import socket
import subprocess
import time
import urllib.request

from gi.repository import Gtk

import tailscale
from traymenu import BAR, beside_bar, label

SERVER = "http://127.0.0.1:1780/jsonrpc"
OWN = "laptop"  # the id that snapclient.service gives this laptop
SIDE_SLIDE_MS = 240
PHONE, COMPUTER = "\U000f011c", "\U000f0322"
LOUD, SILENT = "\U000f057e", "\U000f075f"


def ask(method, **params):
    """The server's answer, or None if there is none."""
    body = json.dumps({"id": 1, "jsonrpc": "2.0", "method": method, "params": params}).encode()
    try:
        with urllib.request.urlopen(SERVER, body, timeout=0.5) as r:
            return json.load(r).get("result")
    except (OSError, ValueError):
        return None


def own_address():
    """This laptop's address on the network. Nothing is sent."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("1.1.1.1", 9))
            return s.getsockname()[0]
    except OSError:
        return ""


def ago(seconds):
    minutes = max(int((time.time() - seconds) / 60), 1)
    for size, unit in ((1440, "d"), (60, "h"), (1, "min")):
        if minutes >= size:
            return f"{minutes // size} {unit} ago"


class SnapcastCard:
    """Lives in a LivePanel, and uses its rows and sliders."""

    def __init__(self, panel):
        self.panel = panel
        self.names = {}  # address: name in Tailscale
        self.asked = set()  # addresses that were looked up
        self.tailscale_address = ""
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, name="card")
        self.box.set_size_request(310, -1)
        after = BAR == "left"  # then this card is on the other side of the panel
        across, down = panel.revealer.get_halign(), panel.revealer.get_valign()
        shield = Gtk.EventBox(valign=down)
        shield.connect("button-press-event", lambda *_: True)  # a click outside closes the panel
        shield.add(self.box)
        beside_bar(self.box, 10)
        self.box.set_margin_start(0)
        self.box.set_margin_end(0)
        self.revealer = Gtk.Revealer(valign=down)
        self.revealer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_RIGHT if after else Gtk.RevealerTransitionType.SLIDE_LEFT)
        self.revealer.set_transition_duration(SIDE_SLIDE_MS)
        self.revealer.add(shield)
        panel.side_revealer = self.revealer
        panel.remove(panel.revealer)
        both = Gtk.Box(halign=across, valign=down)
        for w in (panel.revealer, self.revealer) if after else (self.revealer, panel.revealer):
            both.pack_start(w, False, False, 0)
        card = panel.revealer.get_child().get_child()
        (card.set_margin_end if after else card.set_margin_start)(6)
        panel.add(both)
        panel.revealer.connect("notify::child-revealed", self.show)

    def show(self, *_):
        """Out while Snapcast is on, once the panel itself is down."""
        p = self.panel
        if not p.closing and p.revealer.get_child_revealed():
            self.revealer.set_reveal_child(bool(p.data and p.data["snapcast"]))

    # --- state ------------------------------------------------------------
    def read(self):
        found = ask("Server.GetStatus")
        devices = []
        for group in found["server"]["groups"] if found else ():
            for c in group["clients"]:
                volume, address = c["config"]["volume"], c["host"]["ip"].replace("::ffff:", "")
                devices.append({
                    "id": c["id"], "address": address, "on": c["connected"],
                    "name": c["config"]["name"] or self.name(c, address),
                    "phone": "android" in c["host"]["os"].lower(),
                    "volume": volume["percent"], "muted": volume["muted"],
                    "seen": "" if c["connected"] else ago(c["lastSeen"]["sec"])})
        devices.sort(key=lambda d: (d["id"] != OWN, not d["on"], d["name"].lower()))
        return {"answers": bool(found), "devices": devices,
                "addresses": [a for a in (("Wi-Fi", own_address()), ("Tailscale", self.tailscale_address)) if a[1]]}

    def name(self, client, address):
        if client["id"] == OWN:
            return "This laptop"
        if address not in self.asked:  # once each, because this starts a program
            self.asked.add(address)
            s = tailscale.status()
            self.tailscale_address = ((s.get("Self") or {}).get("TailscaleIPs") or [""])[0]
            for peer in (s.get("Peer") or {}).values():
                self.names.update(dict.fromkeys(peer.get("TailscaleIPs") or [], tailscale.name_of(peer)))
        return self.names.get(address) or client["host"]["name"].removesuffix(".local") or "Unnamed"

    @staticmethod
    def structure(d):
        """All but the volumes, which only move the sliders."""
        return d and (d["answers"], d["addresses"], [{k: v for k, v in c.items() if k != "volume"} for c in d["devices"]])

    @staticmethod
    def values(d):
        return {("device", c["id"]): c["volume"] for c in d["devices"] if c["on"]} if d else {}

    # --- layout -----------------------------------------------------------
    def build(self, d):
        """Nothing changes while it is off, so that the card slides away as it was."""
        if d:
            # The panel's helpers add to its list, so lend them this card.
            p = self.panel
            p.clear(self.box)
            own, p.list = p.list, self.box
            try:
                self.fill(p, d)
            finally:
                p.list = own
            self.box.show_all()
        self.show()

    def fill(self, p, d):
        title = label("\U000f04c3  Snapcast", "title")
        title.set_margin_start(4)
        self.box.pack_start(title, False, False, 4)
        self.box.pack_start(Gtk.Separator(), False, False, 0)
        if not d["answers"]:
            p.section("Waiting for the server…")
            return
        p.section("Devices")
        for c in d["devices"]:
            icon = PHONE if c["phone"] else COMPUTER
            copy = lambda c=c: self.copy(c["name"], c["address"])
            if c["on"]:
                p.row(icon, c["name"], "muted" if c["muted"] else "connected", copy, active=True)
                p.slider(("device", c["id"]), SILENT if c["muted"] else LOUD, 0, 100,
                         lambda v, i=c["id"]: self.set_volume(i, percent=v),
                         on_icon=lambda i=c["id"], m=c["muted"]: self.set_volume(i, muted=not m))
            else:
                p.row(icon, c["name"], c["seen"], copy, key=c["id"],
                      forget=None if c["id"] == OWN else lambda i=c["id"]: ask("Server.DeleteClient", id=i))
        p.section("Connect another  ·  click to copy")
        for network, address in d["addresses"]:
            p.row("\U000f0337", address, network, lambda n=network, a=address: self.copy(n, a))
        note = label("Sound is 1 second late while this is on.", "dim")
        note.set_margin_start(4)
        self.box.pack_start(note, False, False, 4)

    # --- actions ----------------------------------------------------------
    def set_volume(self, key, **change):
        now = next((c for c in self.panel.data["snapcast"]["devices"] if c["id"] == key), None)
        if now:
            volume = {"percent": now["volume"], "muted": now["muted"], **change}
            now["volume"], now["muted"] = volume["percent"], volume["muted"]
            if ask("Client.SetVolume", id=key, volume=volume) is None:
                self.panel.say("Snapcast did not answer", error=True)
        self.panel.queue_refresh()

    def copy(self, name, address):
        try:
            subprocess.run(["wl-copy", address], timeout=3, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            self.panel.say("Could not copy it", error=True)
            return
        self.panel.say(f"Copied {address} ({name})")
