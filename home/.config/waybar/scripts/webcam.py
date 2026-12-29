#!/usr/bin/python3
"""The webcam, for apps that can't use this laptop's camera directly.

  webcam.py run      feed the camera to the virtual webcam (started by webcam.service)
  webcam.py toggle   turn it on or off
  webcam.py icon     print the icon for the bar

The picture settings live in ~/.config/waybar/webcam.json and apply while it runs.
"""
import glob
import json
import os
import shutil
import subprocess
import sys

SETTINGS = os.path.expanduser("~/.config/waybar/webcam.json")
UNIT = "webcam.service"
OLD_UNIT = "libcamera-webcam.service"  # the system service used before this one
WIDTH, HEIGHT = 1280, 720
FPS = 30  # what the sensor delivers; any other label makes motion uneven in apps
TUNING = os.path.expanduser("~/.config/waybar/camera-tuning")
DENOISE = "hqdn3d=1.5:1.5:10:10"  # mostly across time, which keeps detail
# Numbers are in percent.
DEFAULTS = {"brightness": 0, "contrast": 110, "colour": 110, "zoom": 100, "mirror": False,
            "denoise": True}
LIMITS = {"brightness": (-50, 50), "contrast": (50, 200), "colour": (0, 200), "zoom": (100, 300)}


def load():
    settings = dict(DEFAULTS)
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = json.load(f)
        for key, (low, high) in LIMITS.items():
            settings[key] = min(max(int(saved.get(key, settings[key])), low), high)
        for key in ("mirror", "denoise"):
            settings[key] = bool(saved.get(key, DEFAULTS[key]))
    except (OSError, ValueError, TypeError, AttributeError):
        pass  # missing or damaged file: use the defaults
    return settings


def save(settings):
    with open(SETTINGS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
    os.replace(SETTINGS + ".tmp", SETTINGS)


def device():
    """The virtual webcam. Its number can change between restarts."""
    for path in sorted(glob.glob("/sys/devices/virtual/video4linux/video*")):
        if os.path.exists(path + "/max_openers"):  # only v4l2loopback has this
            return "/dev/" + os.path.basename(path)
    return None


def systemctl(*args, user=True):
    return subprocess.run(["systemctl", *(["--user"] if user else []), *args],
                          capture_output=True, text=True)


def is_on():
    return (systemctl("is-active", UNIT).stdout.strip() in ("active", "activating")
            or systemctl("is-active", OLD_UNIT, user=False).stdout.strip() == "active")


def old_unit_enabled():
    return systemctl("is-enabled", OLD_UNIT, user=False).stdout.strip() == "enabled"


def set_on(on):
    """Returns an error message, or an empty string."""
    if systemctl("is-active", OLD_UNIT, user=False).stdout.strip() == "active":
        # sudoers allows exactly this command without a password
        subprocess.run(["sudo", "-n", "/usr/bin/systemctl", "stop", OLD_UNIT],
                       capture_output=True)
    systemctl("reset-failed", UNIT)
    result = systemctl("start" if on else "stop", UNIT)
    refresh_bar()
    return result.stderr.strip() if result.returncode else ""


def refresh_bar():
    subprocess.run(["pkill", "-RTMIN+8", "-x", "waybar"], check=False)


def run():
    import gi
    gi.require_version("Gst", "1.0")
    from gi.repository import Gio, GLib, Gst

    target = device()
    if not target:
        sys.exit("No virtual webcam found. Is the v4l2loopback module loaded?")
    os.environ.setdefault("LIBCAMERA_IPA_CONFIG_PATH", TUNING)
    Gst.init(None)
    # ffmpeg doesn't announce its frame rate, and apps would keep the last one used.
    subprocess.run(["v4l2-ctl", "-d", target, f"--set-output-parm={FPS}"], capture_output=True)
    if load()["denoise"] and shutil.which("ffmpeg"):
        # GStreamer has no noise reduction across frames, so ffmpeg does the last step.
        reader, writer = os.pipe()
        subprocess.Popen(
            ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p",
             "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "pipe:0",
             "-vf", DENOISE + ",format=yuyv422", "-f", "v4l2", target], stdin=reader)
        os.close(reader)
        output = f"video/x-raw,format=I420 ! fdsink fd={writer}"
    else:
        output = f"video/x-raw,format=YUY2 ! v4l2sink device={target}"
    size = f"width={WIDTH},height={HEIGHT}"
    pipeline = Gst.parse_launch(
        f"libcamerasrc ! video/x-raw,{size},framerate={FPS}/1 ! queue max-size-buffers=3 ! videoconvert"
        # From here on in I420, which is less than half the data of the camera's RGBA.
        " ! video/x-raw,format=I420 ! queue max-size-buffers=3"
        f" ! videocrop name=crop ! videoscale add-borders=false ! video/x-raw,{size}"
        " ! videobalance name=balance ! videoflip name=flip ! queue max-size-buffers=3 ! videoconvert"
        " ! " + output)
    crop, balance, flip = (pipeline.get_by_name(n) for n in ("crop", "balance", "flip"))

    def apply(*_):
        s = load()
        balance.props.brightness = s["brightness"] / 100
        balance.props.contrast = s["contrast"] / 100
        balance.props.saturation = s["colour"] / 100
        flip.props.video_direction = 4 if s["mirror"] else 0
        # Cut the same share off every side, in even numbers of pixels.
        cut = (1 - 100 / s["zoom"]) / 2
        crop.props.left = crop.props.right = int(WIDTH * cut / 2) * 2
        crop.props.top = crop.props.bottom = int(HEIGHT * cut / 2) * 2

    loop = GLib.MainLoop()
    failed = []

    def on_message(_bus, message):
        if message.type == Gst.MessageType.ERROR:
            failed.append(message.parse_error()[0].message)
            loop.quit()
        elif message.type == Gst.MessageType.EOS:
            failed.append("The camera stopped")
            loop.quit()
        return True

    apply()
    watch = Gio.File.new_for_path(SETTINGS).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
    watch.connect("changed", apply)
    bus = pipeline.get_bus()
    bus.add_signal_watch()
    bus.connect("message", on_message)
    for sig in (2, 15):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, sig, loop.quit)
    pipeline.set_state(Gst.State.PLAYING)
    refresh_bar()
    loop.run()
    pipeline.set_state(Gst.State.NULL)
    if failed:
        sys.exit(failed[0])


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) == 2 else ""
    if command == "run":
        run()
    elif command == "toggle":
        error = set_on(not is_on())
        if error:
            subprocess.run(["notify-send", "-a", "Webcam", "Webcam", error], check=False)
    elif command == "icon":
        print(" \U000f0100 " if is_on() else " \U000f05df ")
    else:
        sys.exit(__doc__)
