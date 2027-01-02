#!/bin/bash
# Set up this desktop on Arch Linux. Run it as your normal user, not with sudo.
#
#   ./install.sh                 packages and config, then asks about the extras
#   ./install.sh --yes           the same without questions, and without the extras
#
# One part only:
#   ./install.sh --packages      install the packages
#   ./install.sh --config        copy the config (your old files are backed up first)
#   ./install.sh --login         the login screen (SDDM)
#   ./install.sh --firefox       let Firefox follow the theme
#   ./install.sh --vscodium      let VSCodium follow the theme
#   ./install.sh --swipe         app icons for workspaces, and a highlight that follows a three-finger swipe
#   ./install.sh --wallpapers    download all the wallpapers
set -euo pipefail

here=$(dirname "$(readlink -f "$0")")
theme=arch

say() { printf '\n\033[1;34m==>\033[0m \033[1m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m  ! %s\033[0m\n' "$*"; }
ask() { local a; read -rp "$1 [y/N] " a || return 1; [[ $a == [yY]* ]]; }
list() { sed 's/#.*//' "$here/packages/$1" | xargs; }

[ "$EUID" -ne 0 ] || { echo "Run this as your normal user. It asks for your password when needed."; exit 1; }

packages() {
    command -v pacman > /dev/null || { echo "This needs Arch Linux (pacman)."; exit 1; }
    say "Installing packages"
    # shellcheck disable=SC2046
    sudo pacman -Syu --needed $(if [ -n "${yes:-}" ]; then echo --noconfirm; fi) $(list pacman.txt)

    local missing helper=""
    missing=$(for p in $(list aur.txt); do pacman -Qq "$p" > /dev/null 2>&1 || echo "$p"; done)
    [ -n "$missing" ] || return 0
    for h in yay paru; do command -v $h > /dev/null && { helper=$h; break; }; done
    say "Installing from the AUR: $(echo $missing)"
    if [ -n "$helper" ]; then
        # shellcheck disable=SC2086
        $helper -S --needed ${yes:+--noconfirm} $missing
    else
        sudo pacman -S --needed --noconfirm base-devel git
        local dir; dir=$(mktemp -d)
        for p in $missing; do
            git clone --depth 1 "https://aur.archlinux.org/$p.git" "$dir/$p"
            (
                cd "$dir/$p"
                # The keys that the package itself says its source is signed with
                keys=$(makepkg --printsrcinfo | sed -n 's/^\s*validpgpkeys = //p')
                # shellcheck disable=SC2086
                [ -z "$keys" ] || gpg --keyserver hkps://keyserver.ubuntu.com --recv-keys $keys
                makepkg -si --needed ${yes:+--noconfirm}
            )
        done
        rm -rf "$dir"
    fi
}

config() {
    say "Copying the config"
    local backup file target saved=0
    backup="$HOME/.config-backup-$(date +%Y%m%d-%H%M%S)"
    while IFS= read -r -d '' file; do
        file=${file#./}
        target="$HOME/$file"
        if [ -e "$target" ] || [ -L "$target" ]; then
            mkdir -p "$backup/$(dirname "$file")"
            cp -a "$target" "$backup/$file"
            saved=1
        fi
        mkdir -p "$(dirname "$target")"
        rm -f "$target"
        cp -p "$here/home/$file" "$target"
    done < <(cd "$here/home" && find . -type f -print0)
    [ $saved = 0 ] || echo "Your old files are in $backup"

    sed -i "s|__HOME__|$HOME|g" "$HOME/.config/waybar/wallpaper.json"
    sed -i "s|\"~/.config/waybar/swipe|\"$HOME/.config/waybar/swipe|" "$HOME/.config/waybar/config"
    mkdir -p "$HOME/.config/backgrounds"
    fc-cache -f "$HOME/.local/share/fonts" 2> /dev/null || true  # the symbols of the Bleach, One Piece and Naruto themes
    # So that apps notice the new kitty icon
    gtk-update-icon-cache -qft "$HOME/.local/share/icons/hicolor" 2> /dev/null || true

    # The brightness slider in the notification panel needs the screen's own name
    local light; light=$(ls /sys/class/backlight 2> /dev/null | head -1)
    [ -z "$light" ] || sed -i "s/\"device\": \"[^\"]*\"/\"device\": \"$light\"/" "$HOME/.config/swaync/config.json"

    if ! grep -qs 'archfetch --startup' "$HOME/.bashrc"; then
        [ ! -f "$HOME/.bashrc" ] || { mkdir -p "$backup"; cp -a "$HOME/.bashrc" "$backup/"; }
        cat "$here/bashrc" >> "$HOME/.bashrc"
    fi

    xdg-mime default thunar.desktop inode/directory x-directory/normal 2> /dev/null || true
    xdg-mime default org.gnome.FileRoller.desktop application/zip application/x-tar \
        application/x-compressed-tar application/x-xz-compressed-tar \
        application/x-bzip2-compressed-tar application/x-zstd-compressed-tar 2> /dev/null || true

    # This also draws the lock screen logo and builds the GTK theme
    say "Applying the $theme theme"
    local run=()
    [ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ] || run=(dbus-run-session --)
    "${run[@]}" "$HOME/.config/waybar/scripts/themes.py" "$theme" 2>&1 | grep -v '^Login screen:' || true
}

services() {
    [ -d /run/systemd/system ] || return 0
    say "Turning on Bluetooth and power profiles"
    sudo systemctl enable --now bluetooth.service power-profiles-daemon.service || warn "Could not turn them on"
    if ! systemctl is-enabled --quiet NetworkManager.service; then
        warn "The Wi-Fi tray needs NetworkManager, which is off. If nothing else manages your"
        warn "network, turn it on with: sudo systemctl enable --now NetworkManager"
    fi
}

login() {
    say "Installing the login screen"
    # A fresh SDDM has no config file yet, and the theme's installer changes this line
    grep -qs '^Current=' /etc/sddm.conf || printf '\n[Theme]\nCurrent=\n' | sudo tee -a /etc/sddm.conf > /dev/null
    sudo "$HOME/.config/sddm-theme/install.sh"
    if [ -d /run/systemd/system ] && ! systemctl is-enabled --quiet sddm.service; then
        sudo systemctl enable sddm.service || warn "Another login manager is on. Turn it off, then: sudo systemctl enable sddm"
    fi
}

firefox() {
    say "Firefox"
    local found="" profile dir="$HOME/.config/waybar/firefox-theme"
    local pref='user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);'
    for profile in "$HOME"/.mozilla/firefox/*.default*; do
        [ -f "$profile/prefs.js" ] || continue
        found=1
        mkdir -p "$profile/chrome"
        for f in userChrome.css userContent.css; do
            if [ -e "$profile/chrome/$f" ] && [ ! -L "$profile/chrome/$f" ] && ! cmp -s "$dir/$f" "$profile/chrome/$f"; then
                mv "$profile/chrome/$f" "$profile/chrome/$f.before"
            fi
        done
        ln -sf "$dir/userChrome.css" "$profile/chrome/userChrome.css"
        # This one has to be a copy: Firefox doesn't let the page read outside the profile
        cp "$dir/userContent.css" "$profile/chrome/userContent.css"
        grep -qsF "$pref" "$profile/user.js" || echo "$pref" >> "$profile/user.js"
        echo "Set up $(basename "$profile")"
    done
    if [ -n "$found" ]; then echo "Restart Firefox to see it."
    else warn "No Firefox profile found. Start Firefox once, then run: ./install.sh --firefox"; fi
}

vscodium() {
    say "VSCodium"
    command -v codium > /dev/null || { warn "VSCodium isn't installed"; return 0; }
    codium --install-extension "$HOME/.config/waybar/vscodium-theme/desktop-theme.vsix"
    echo "Now choose the colour theme called Desktop in VSCodium (Ctrl+K Ctrl+T)."
}

swipe() {
    say "Workspace swipe"
    "$HOME/.config/waybar/swipe/install.sh"
}

wallpapers() {
    say "Downloading the wallpapers"
    "$here/wallpapers.py" || warn "Some are missing. Run ./wallpapers.py again to retry."
}

case "${1:-}" in
    --packages | --config | --login | --firefox | --vscodium | --swipe | --wallpapers) "${1#--}"; exit ;;
    --yes) yes=1 ;;
    "") ;;
    *) sed -n '2,/^set/{/^#/s/^# \{0,1\}//p}' "$0"; exit 1 ;;
esac

packages
config
services
if [ -z "${yes:-}" ]; then
    echo
    ! ask "Use the matching login screen (SDDM)?" || login
    ! ask "Let Firefox follow the theme?" || firefox
    ! ask "Let VSCodium follow the theme?" || vscodium
    if ask "Let the workspace highlight follow a three-finger swipe (needs to read the touchpad)?"; then
        swipe
    else
        "$HOME/.config/waybar/swipe/install.sh" --build  # the app icons work without it
    fi
    ! ask "Download the wallpapers (about 1.3 GB)?" || wallpapers
fi
say "Done. Log out, choose Hyprland on the login screen, and press SUPER+W for a wallpaper."
