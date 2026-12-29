#!/usr/bin/python3
"""Screenshots and screen recording, for the capture panel and the bar.

  capture.py shot area|window|screen     take a screenshot (hyprshot)
  capture.py record area|screen          start recording (wf-recorder)
  capture.py stop                        finish the recording
  capture.py toggle                      stop, or start recording the screen
  capture.py icon                        the icon for the bar, as JSON

Choices are kept in ~/.local/state/waybar-capture.json.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
SETTINGS = HOME + "/.local/state/waybar-capture.json"
NOW = RUN + "/waybar-recording.json"  # the recording that is going on
PICTURES, VIDEOS = HOME + "/Pictures", HOME + "/Videos/Recordings"
DEFAULTS = {"edit": False, "delay": 0, "sound": "none"}
SOUNDS = ("none", "computer", "microphone")


def load():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            saved = json.load(f)
        s = {k: saved.get(k, v) for k, v in DEFAULTS.items()}
    except (OSError, ValueError, AttributeError):
        s = dict(DEFAULTS)
    if s["sound"] not in SOUNDS or not isinstance(s["delay"], int) or not 0 <= s["delay"] <= 60:
        return dict(DEFAULTS)
    return s


def save(settings):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    with open(SETTINGS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
    os.replace(SETTINGS + ".tmp", SETTINGS)


def output(*command):
    return subprocess.run(command, capture_output=True, text=True, timeout=5).stdout.strip()


def tell(title, text=""):
    subprocess.run(["notify-send", "-a", "Capture", title, text], check=False)


def refresh_bar():
    subprocess.run(["pkill", "-RTMIN+12", "-x", "waybar"], check=False)


def recording():
    """{"pid", "file", "since"} of the recording that is going on, or None."""
    try:
        with open(NOW, encoding="utf-8") as f:
            now = json.load(f)
        with open(f"/proc/{now['pid']}/comm", encoding="utf-8") as f:
            return now if f.read().strip() == "wf-recorder" else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def screen():
    """The screen in use."""
    return next(m["name"] for m in json.loads(output("hyprctl", "monitors", "-j")) if m["focused"])


def shot(what):
    s = load()
    time.sleep(s["delay"])
    mode = {"area": ["-m", "region"], "window": ["-m", "window"],
            "screen": ["-m", "output", "-m", "active"]}[what]
    os.makedirs(PICTURES, exist_ok=True)
    command = ["hyprshot", *mode, "-o", PICTURES]
    if s["edit"]:
        name = time.strftime("%Y-%m-%d-%H%M%S_edited.png")
        command = ["hyprshot", *mode, "--raw"]
        picture = subprocess.run(command, capture_output=True).stdout
        if picture:  # empty if it was cancelled
            subprocess.run(["swappy", "-f", "-", "-o", f"{PICTURES}/{name}"], input=picture)
            if os.path.exists(f"{PICTURES}/{name}"):
                tell("Screenshot saved", name)
        return
    subprocess.run(command)


def encoders():
    """The graphics chip first, because it keeps the processor cool, then software."""
    if os.path.exists("/dev/dri/renderD128"):
        yield ["-c", "h264_vaapi", "-d", "/dev/dri/renderD128"]
    yield ["-c", "libx264", "-x", "yuv420p", "-p", "preset=veryfast", "-p", "crf=22"]


def record(what):
    if recording():
        return
    if not shutil.which("wf-recorder"):
        tell("Recording needs wf-recorder", "sudo pacman -S wf-recorder")
        return
    s = load()
    if what == "area":
        area = output_area()
        if not area:
            return
        where = ["-g", area]
    else:
        where = ["-o", screen()]
    time.sleep(s["delay"])
    sound = []
    if s["sound"] == "computer":
        sound = ["--audio=" + output("pactl", "get-default-sink") + ".monitor"]
    elif s["sound"] == "microphone":
        sound = ["--audio=" + output("pactl", "get-default-source")]
    os.makedirs(VIDEOS, exist_ok=True)
    file = time.strftime(f"{VIDEOS}/%Y-%m-%d-%H%M%S.mp4")
    for encoder in encoders():
        with open(RUN + "/waybar-recording.log", "w") as log:
            p = subprocess.Popen(["wf-recorder", "-y", *where, *encoder, *sound, "-f", file],
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        try:
            p.wait(1.5)  # it only ends this soon if something is wrong
        except subprocess.TimeoutExpired:
            with open(NOW, "w", encoding="utf-8") as f:
                json.dump({"pid": p.pid, "file": file, "since": time.time() - 1.5}, f)
            refresh_bar()
            p.wait()
            ended(file)
            return
    tell("Could not start recording", "Details: " + RUN + "/waybar-recording.log")


def output_area():
    r = subprocess.run(["slurp"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def ended(file):
    if os.path.exists(NOW):
        os.unlink(NOW)
    refresh_bar()
    if os.path.exists(file) and os.path.getsize(file):
        tell("Recording saved", file.replace(HOME, "~", 1))
    else:
        tell("The recording failed", "Details: " + RUN + "/waybar-recording.log")


def stop():
    now = recording()
    if now:
        os.kill(now["pid"], signal.SIGINT)  # it finishes the file; record() then reports it


def icon():
    now = recording()
    print(json.dumps({"text": "\U000f044a" if now else "\U000f0e51", "class": "recording" if now else ""}))


def main():
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "shot" and a[1] in ("area", "window", "screen"):
        shot(a[1])
    elif len(a) == 2 and a[0] == "record" and a[1] in ("area", "screen"):
        record(a[1])
    elif a == ["toggle"]:
        stop() if recording() else record("screen")
    elif a == ["stop"]:
        stop()
    elif a == ["icon"]:
        icon()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
