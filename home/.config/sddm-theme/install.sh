#!/bin/bash
# Install the login theme:  sudo ./install.sh        Go back:  sudo ./install.sh --undo
set -euo pipefail
here=$(dirname "$(readlink -f "$0")")
conf=/etc/sddm.conf
backup=/etc/sddm.conf.before-arch-ascii

[ "$EUID" -eq 0 ] || { echo "Run this with sudo"; exit 1; }

if [ "${1:-}" = --undo ]; then
    [ -f "$backup" ] || { echo "Nothing to undo"; exit 1; }
    cp "$backup" "$conf"
    echo "Back to: $(grep '^Current=' "$conf")"
    exit 0
fi

grep -q '^Current=' "$conf" || { echo "No Current= line in $conf, stopping"; exit 1; }
rm -rf /usr/share/sddm/themes/arch-ascii
cp -r --no-preserve=ownership "$here/arch-ascii" /usr/share/sddm/themes/
chmod -R u=rwX,go=rX /usr/share/sddm/themes/arch-ascii
# Lets themes.py change the colours later without a password. Only this file, which holds
# nothing but colours: the login screen's code stays writable by root alone.
user=/usr/share/sddm/themes/arch-ascii/theme.conf.user
touch "$user"
chown "${SUDO_USER:-root}" "$user"
chmod 644 "$user"
[ -f "$backup" ] || cp "$conf" "$backup"
sed -i 's/^Current=.*/Current=arch-ascii/' "$conf"
echo "Installed. You will see it the next time you log out or restart."
