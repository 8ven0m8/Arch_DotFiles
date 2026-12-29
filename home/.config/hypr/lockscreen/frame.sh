#!/bin/bash
# Print the current frame of the lock screen logo. Uses only shell built-ins,
# because hyprlock runs it many times a second.
ms=$(( ${EPOCHREALTIME/[.,]/} / 1000 ))
printf '%s' "$(<"${0%/*}/frames/$(( ms / 125 % 48 )).txt")"
