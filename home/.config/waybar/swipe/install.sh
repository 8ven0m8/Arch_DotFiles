#!/bin/bash
# The workspace highlight in the bar follows three-finger swipes, and the numbers turn into app
# icons. This builds the module for Waybar and, for the swipes, lets you (not other users) read the touchpad, which needs your password.
# Reading the touchpad shows finger movement and taps, not the keyboard.
#
#   ./install.sh          build it and allow reading the touchpad
#   ./install.sh --build  only build it
#   ./install.sh --undo   take the permission back
#
# Restart Waybar afterwards.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
rule=/etc/udev/rules.d/91-touchpad-read.rules
root=${ROOT:-sudo}  # ROOT=pkexec asks in a window

if [ "${1:-}" = --undo ]; then
    # shellcheck disable=SC2016
    $root /bin/sh -c 'rm -f "$1"; udevadm control --reload
        for d in /dev/input/event*; do setfacl -x "u:$2" "$d" 2> /dev/null; done; true' sh "$rule" "$USER"
    echo "Undone. Restart Waybar."
    exit
fi

# shellcheck disable=SC2046
gcc -std=gnu17 -O2 -Wall -Wextra -fPIC -shared -o swipe.so.new swipe.c icons.c \
    $(pkg-config --cflags --libs gtk+-3.0 gio-unix-2.0 json-glib-1.0 libinput libudev) -lm
mv swipe.so.new swipe.so  # a new file, because the running bar has the old one open
echo "Built swipe.so"
[ "${1:-}" != --build ] || exit 0

# shellcheck disable=SC2016
$root /bin/sh -c '
    printf "%s\n" "# Lets $2 read the touchpad, for the workspace swipe in Waybar" \
        "ACTION!=\"remove\", SUBSYSTEM==\"input\", KERNEL==\"event*\", ENV{ID_INPUT_TOUCHPAD}==\"1\", RUN+=\"/usr/bin/setfacl -m u:$2:r \$env{DEVNAME}\"" > "$1"
    udevadm control --reload
    for d in /dev/input/event*; do
        if udevadm info -q property "$d" | grep -qx ID_INPUT_TOUCHPAD=1; then setfacl -m "u:$2:r" "$d"; fi
    done' sh "$rule" "$USER"
echo "You can read the touchpad now. Restart Waybar."
