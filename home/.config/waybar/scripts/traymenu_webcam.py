"""Webcam panel for traymenu.py. The camera itself is run by webcam.py."""
import glob
import os

import gi

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst, Gtk  # noqa: E402

import webcam  # noqa: E402
from traymenu import LivePanel, button, label  # noqa: E402

PREVIEW = (320, 180)
SLIDERS = (("brightness", "Brightness"), ("contrast", "Contrast  "),
           ("colour", "Colour    "), ("zoom", "Zoom      "))


def camera_users(path):
    """Names of the apps that have the virtual webcam open."""
    relay = webcam.systemctl("show", webcam.UNIT, "-P", "MainPID").stdout.strip()
    names = set()
    for fd in glob.glob("/proc/[0-9]*/fd/*"):
        pid = fd.split("/")[2]
        if pid in (relay, str(os.getpid())):
            continue
        try:
            if os.readlink(fd) == path:
                with open(f"/proc/{pid}/stat") as f:
                    if f.read().rsplit(")", 1)[1].split()[1] == relay:
                        continue  # the noise reduction step
                with open(f"/proc/{pid}/comm") as f:
                    names.add(f.read().strip())
        except OSError:
            continue  # closed meanwhile, or another user's process
    return sorted(names - {"wireplumber", "pipewire"})


class WebcamPanel(LivePanel):
    title = "\U000f0100  Webcam"
    side = "left"  # its button is on the left of the bar
    has_scan = False
    footer = None
    max_height = 820

    def __init__(self):
        super().__init__()
        Gst.init(None)
        self.settings = webcam.load()
        self.preview = None   # the running preview pipeline
        self.saving = 0
        self._refresh()
        GLib.timeout_add_seconds(2, lambda: (self.queue_refresh(), True)[1])
        self.connect("destroy", lambda *_: self.stop_preview())

    # --- state ------------------------------------------------------------
    def read(self):
        path = webcam.device()
        on = webcam.is_on()
        return {
            "device": path, "on": on,
            "users": camera_users(path) if path and on else [],
            "startup": webcam.old_unit_enabled()
            or webcam.systemctl("is-enabled", webcam.UNIT).stdout.strip() == "enabled",
        }

    def structure(self, d):
        return (d["device"], d["on"], d["startup"], d["users"], bool(self.preview),
                self.settings["mirror"], self.settings["denoise"])

    def values(self, d):
        return self.settings

    # --- layout -----------------------------------------------------------
    def build(self, d):
        if not d["device"]:
            self.section("No virtual webcam found (v4l2loopback)")
            return
        self.set_switch(d["on"])
        if not d["on"]:
            self.stop_preview()
            text = "Camera is off"
        elif d["users"]:
            text = "\U000f044b In use by " + ", ".join(d["users"])
        else:
            text = "Camera is on, no app is using it"
        state = label(text, "error" if d["users"] else "dim")
        state.set_margin_start(4)
        self.list.pack_start(state, False, False, 2)

        if d["on"]:
            self.row("\U000f0209" if self.preview else "\U000f0208",
                     "Hide preview" if self.preview else "Show preview", "", self.toggle_preview)

        self.section("After a restart")
        choice = Gtk.Box(homogeneous=True)
        for text, value in (("Camera off", False), ("Camera on", True)):
            style = ("chosen",) if value == d["startup"] else ()
            choice.pack_start(button(text, lambda v=value: self.set_startup(v), *style),
                              True, True, 0)
        self.list.pack_start(choice, False, False, 0)

        self.section("Picture")
        for key, name in SLIDERS:
            self.slider(key, name, *webcam.LIMITS[key], lambda v, k=key: self.change(k, v))
        mirror = self.settings["mirror"]
        self.row("\U000f0132" if mirror else "\U000f0131", "Mirror the picture", "",
                 lambda: self.change("mirror", not self.settings["mirror"]), active=mirror)
        clean = self.settings["denoise"]
        self.row("\U000f0132" if clean else "\U000f0131", "Reduce grain", "",
                 self.toggle_denoise, active=clean)
        self.row("\U000f099b", "Reset picture", "", self.reset)

    # --- actions ----------------------------------------------------------
    def set_power(self, on, restart=False):
        self.stop_preview()
        if restart:
            webcam.set_on(False)
        error = webcam.set_on(on)
        self.say(error, error=bool(error))
        if on and not error:
            GLib.timeout_add(2500, self.check_started)
        self.queue_refresh()

    def check_started(self):
        if webcam.systemctl("is-active", webcam.UNIT).stdout.strip() != "active":
            self.say("The camera did not start. Is another app using it?", error=True)
        self.queue_refresh()
        return False

    def set_startup(self, on):
        def finish(code=0, err=""):
            if code == 126:
                self.say("Cancelled, nothing changed")
            elif code:
                self.say(err or "Could not change this", error=True)
            else:
                r = webcam.systemctl("enable" if on else "disable", webcam.UNIT)
                self.say(r.stderr.strip() if r.returncode else
                         "The camera will be " + ("on" if on else "off") + " after a restart",
                         error=bool(r.returncode))
            self.queue_refresh()

        if webcam.old_unit_enabled():
            # Only the first time: the old service starts at boot, before anyone logs in.
            self.stop_preview()
            self.as_root(f"systemctl disable {webcam.OLD_UNIT}", (), finish)
        else:
            finish()

    def change(self, key, value):
        self.settings[key] = value
        if not self.saving:
            self.saving = GLib.timeout_add(80, self.store)
        if key == "mirror":
            self.queue_refresh()

    def store(self):
        self.saving = 0
        try:
            webcam.save(self.settings)
        except OSError as e:
            self.say(f"Could not save: {e}", error=True)
        return False

    def toggle_denoise(self):
        self.settings["denoise"] = not self.settings["denoise"]
        self.store()
        self.restart()

    def restart(self):
        """Noise reduction is set up when the camera starts, so start it again."""
        if self.data["on"]:
            self.stop_preview()
            self.set_power(True, restart=True)
        self.queue_refresh()

    def reset(self):
        restart = self.settings["denoise"] != webcam.DEFAULTS["denoise"]
        self.settings = dict(webcam.DEFAULTS)
        self.store()
        if restart:
            self.restart()
        self.shape = object()  # rebuild, so the sliders move too
        self.queue_refresh()

    # --- preview ----------------------------------------------------------
    def toggle_preview(self):
        if self.preview:
            self.stop_preview()
        else:
            self.start_preview()
        self.queue_refresh()

    def start_preview(self):
        width, height = PREVIEW
        self.preview = Gst.parse_launch(
            f"v4l2src device={self.data['device']} ! queue leaky=downstream max-size-buffers=2"
            f" ! videoconvert ! videoscale ! video/x-raw,width={width * 2},height={height * 2}"
            " ! videoconvert ! gtksink name=sink sync=false")
        # The video asks for its full size, which would stretch the panel. A scroller
        # that never scrolls holds it to the preview size and keeps it sharp.
        self.picture = Gtk.ScrolledWindow(halign=Gtk.Align.CENTER)
        self.picture.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.EXTERNAL)
        self.picture.set_size_request(width, height)
        picture = self.preview.get_by_name("sink").props.widget
        picture.set_size_request(width, height)
        self.picture.add(picture)
        # Above the list, which gets rebuilt; that would destroy the picture.
        card = self.scroll.get_parent()
        card.pack_start(self.picture, False, False, 4)
        card.reorder_child(self.picture, card.get_children().index(self.scroll))
        self.picture.show_all()
        bus = self.preview.get_bus()
        bus.add_signal_watch()
        bus.connect("message::error", self.preview_failed)
        self.preview.set_state(Gst.State.PLAYING)

    def preview_failed(self, *_):
        self.stop_preview()
        self.say("No picture from the camera yet, try again in a moment", error=True)
        self.queue_refresh()

    def stop_preview(self):
        if self.preview:
            self.preview.get_bus().remove_signal_watch()
            self.preview.set_state(Gst.State.NULL)
            self.preview = None
            self.picture.destroy()

    def close_panel(self, *_):
        self.stop_preview()
        return super().close_panel()
