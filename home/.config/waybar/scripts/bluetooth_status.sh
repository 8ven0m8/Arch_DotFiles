#!/bin/bash
# bluetooth_status.sh          print the icon for the bar
# bluetooth_status.sh toggle   turn Bluetooth on or off

# Only shell built-ins, because the bar asks often
on() {
    local radio
    for radio in /sys/class/rfkill/*; do
        [ "$(< "$radio/type")" = bluetooth ] && [ "$(< "$radio/soft")" = 0 ] && return
    done 2> /dev/null
    return 1
}

if [ "$1" = toggle ]; then
    if on; then
        rfkill block bluetooth
    else
        rfkill unblock bluetooth
        # The adapter needs a moment before it can be powered on
        for _ in 1 2 3 4 5 6 7 8 9 10; do
            sleep 0.3
            timeout 2 bluetoothctl show | grep -q "Powered: yes" && break
            timeout 2 bluetoothctl power on > /dev/null 2>&1
        done
    fi
    pkill -RTMIN+11 -x waybar
    exit
fi

if on; then
    echo "󰂯"
else
    echo "󰂲"
fi
