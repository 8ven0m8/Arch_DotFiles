#!/bin/bash
# The wallpaper's name for the bar. wallpaper.py tells the bar when it changes.
# At login the bar can be there before the wallpaper is, so wait for it a little.
for _ in {1..20}; do
    wall=$(awww query 2> /dev/null)
    [[ $wall == *"image: "* ]] && break
    sleep 0.5
done
wall=${wall##*image: }
wall=${wall##*/}
echo "${wall%.*}"
