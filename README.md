# Arch dotfiles

A Hyprland desktop for Arch Linux with thirteen themes, and a fourteenth that takes its colours from the wallpaper. One click recolours the bar, its trays, notifications, launcher, power menu, lock screen, login screen, GTK apps, Firefox, Brave and VSCodium together.

![Kanagawa theme](screenshots/theme-kanagawa.jpg)

## Themes

<table>
  <tr>
    <td align="center" width="33%"><img src="screenshots/theme-arch.jpg" alt="Arch theme"><br><b>Arch</b><br><sub>Arch blue on neutral grey, apps keep their stock look</sub></td>
    <td align="center" width="33%"><img src="screenshots/theme-bleach.jpg" alt="Bleach theme"><br><b>Bleach</b><br><sub>ink, blood red and Quincy blue, with its own symbols</sub></td>
    <td align="center" width="33%"><img src="screenshots/theme-catppuccin.jpg" alt="Catppuccin theme"><br><b>Catppuccin</b><br><sub>soft mauve and peach</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="screenshots/theme-cosmic.jpg" alt="Cosmic theme"><br><b>Cosmic</b><br><sub>nebula violet, star gold and teal on deep space</sub></td>
    <td align="center" width="33%"><img src="screenshots/theme-cyberpunk.jpg" alt="Cyberpunk theme"><br><b>Cyberpunk</b><br><sub>acid yellow, cyan and magenta on near-black</sub></td>
    <td align="center" width="33%"><img src="screenshots/theme-evergreen.jpg" alt="Evergreen theme"><br><b>Evergreen</b><br><sub>mint and moss</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="screenshots/theme-kanagawa.jpg" alt="Kanagawa theme"><br><b>Kanagawa</b><br><sub>orange and wave blue on ink</sub></td>
    <td align="center" width="33%"><img src="screenshots/theme-monochrome.jpg" alt="Monochrome theme"><br><b>Monochrome</b><br><sub>white on charcoal</sub></td>
    <td align="center" width="33%"><img src="screenshots/theme-ocean.jpg" alt="Ocean theme"><br><b>Ocean</b><br><sub>sky blue on slate</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="screenshots/theme-naruto.jpg" alt="Naruto theme"><br><b>Naruto</b><br><sub>warm black, fox orange and gold, with its own symbols</sub></td>
    <td align="center" width="33%"><img src="screenshots/theme-one-piece.jpg" alt="One Piece theme"><br><b>One Piece</b><br><sub>sea indigo, straw gold and red, with its own symbols</sub></td>
    <td align="center" width="33%"><img src="screenshots/theme-sakura.jpg" alt="Sakura theme"><br><b>Sakura</b><br><sub>cherry pink on plum</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="screenshots/theme-vintage.jpg" alt="Vintage theme"><br><b>Vintage</b><br><sub>warm copper and tan</sub></td>
  </tr>
</table>

### Bleach, more than colours

After the Thousand-Year Blood War. The bar turns into ink strokes, workspaces get kanji numbers, and the symbols become a hollow mask, a Hell Butterfly, Zangetsu and others. The lock screen, power menu, trays and terminal greeting follow. Switching to another theme takes all of it away again.

<table>
  <tr>
    <td align="center" width="50%"><img src="screenshots/bleach-lock.jpg" alt="Lock screen of the Bleach theme"></td>
    <td align="center" width="50%"><img src="screenshots/bleach-power.jpg" alt="Power menu of the Bleach theme"></td>
  </tr>
</table>

The clock tray gets a second map: Seireitei from above, in characters, lit like your own city is right now. `M` or the buttons switch between it and the world.

<p align="center"><img src="screenshots/bleach-seireitei.jpg" width="80%" alt="Map of Seireitei in the clock tray"></p>

### One Piece, everything at once

The left of the bar is a scroll, the middle a Gear 5 cloud, and the right a wave like on a woodblock print. The battery is a drumstick, keep awake a Den Den Mushi, and pop-ups are wanted posters, with one for you on the lock screen. The clock tray has a map of the Grand Line with the way of the Straw Hats.

<table>
  <tr>
    <td align="center" width="50%"><img src="screenshots/one-piece-map.jpg" alt="Map of the Grand Line in the clock tray"></td>
    <td align="center" width="50%"><img src="screenshots/one-piece-lock.jpg" alt="Lock screen of the One Piece theme"></td>
  </tr>
</table>

### Naruto, everything at once

The left of the bar is a summoning scroll, the middle an Akatsuki cloak, and the right the chakra of the Nine-Tails. Workspaces are numbered with hand signs, the battery is a bowl of ramen, Wi-Fi a Rinnegan, and pop-ups are paper bombs. The clock tray has a map of the ninja world, and a scroll with your name hangs on the lock screen.

<table>
  <tr>
    <td align="center" width="50%"><img src="screenshots/naruto-map.jpg" alt="Map of the ninja world in the clock tray"></td>
    <td align="center" width="50%"><img src="screenshots/naruto-lock.jpg" alt="Lock screen of the Naruto theme"></td>
  </tr>
</table>

Any theme can do this: put `@define-color skin NAME;` in its file, and the extra styles and pictures in `themes/NAME/`.

### Camouflage, the adaptive theme

It makes its colours from the picture on screen, again for every new wallpaper.

<table>
  <tr>
    <td align="center" width="33%"><img src="screenshots/camouflage-1.jpg" alt="Camouflage theme with northern lights"></td>
    <td align="center" width="33%"><img src="screenshots/camouflage-2.jpg" alt="Camouflage theme with violet trees"></td>
    <td align="center" width="33%"><img src="screenshots/camouflage-3.jpg" alt="Camouflage theme with an autumn lake"></td>
  </tr>
</table>

## The bar

Workspaces show the icon of the app you used last in them, with a count if there are more windows. An empty one shows its number. The highlight follows your fingers during a three-finger swipe:

<p align="center"><img src="screenshots/workspaces.gif" alt="The highlight gliding between workspace icons" width="480"></p>

Hold `SUPER+ALT+H` and press an arrow to move the bar to that side of the screen. The trays, notifications and launcher come along, and with the bar at the left or right, workspaces slide and swipe up and down.

<table>
  <tr>
    <td align="center" width="33%"><img src="screenshots/bar-left.jpg" alt="Bar on the left"><br><b>Left</b><br><sub>percentages move under their icons</sub></td>
    <td align="center" width="33%"><img src="screenshots/bar-right.jpg" alt="Bar on the right with the theme tray"><br><b>Right</b><br><sub>trays open beside the bar</sub></td>
    <td align="center" width="33%"><img src="screenshots/bar-bottom.jpg" alt="Bar at the bottom with the wallpaper tray"><br><b>Bottom</b><br><sub>trays slide up</sub></td>
  </tr>
</table>

## Music

While something is playing, a music card opens beside the notifications. Its turntable is drawn in ASCII: the needle drops when you press play, the record carries the album cover, and it coasts to a stop when you pause.

<p align="center"><img src="screenshots/music.webp" alt="The music card with its spinning ASCII record" width="384"></p>

It works with anything that supports media keys, such as Spotify, browsers and most players. Click the record to play or pause.

## Trays and screens

Everything in the bar opens a tray that slides out from under it.

<table>
  <tr>
    <td align="center" width="50%"><img src="screenshots/tray-wallpaper.jpg" alt="Wallpapers"><br><b>Wallpapers</b><br><sub>folders on the left, pictures and animations on the right</sub></td>
    <td align="center" width="50%"><img src="screenshots/tray-clock.jpg" alt="Clock"><br><b>Clock</b><br><sub>world clocks, a live daylight map, weather, and your calendar as a strip of day cards</sub></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img src="screenshots/tray-display.jpg" alt="Displays"><br><b>Displays</b><br><sub>layout, resolution, scale, HDR and night light</sub></td>
    <td align="center" width="50%"><img src="screenshots/tray-notifications.jpg" alt="Notifications"><br><b>Notifications</b><br><sub>with the icon of each app, and reminders ten minutes before calendar events</sub></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img src="screenshots/tray-theme.jpg" alt="Themes"><br><b>Themes</b><br><sub>one click recolours everything</sub></td>
    <td align="center" width="50%"><img src="screenshots/tray-awake.jpg" alt="Keep awake"><br><b>Keep awake</b><br><sub>when the screen locks, turns off or sleeps</sub></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img src="screenshots/cheatsheet.jpg" alt="Cheat sheet"><br><b>Cheat sheet</b><br><sub>every shortcut and your own notes, with search</sub></td>
    <td align="center" width="50%"><img src="screenshots/tray-capture.jpg" alt="Capture"><br><b>Capture</b><br><sub>screenshots, screen recording, and copying text or a colour off the screen</sub></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img src="screenshots/launcher.jpg" alt="App launcher"><br><b>App launcher</b><br><sub>wofi</sub></td>
    <td align="center" width="50%"><img src="screenshots/power.jpg" alt="Power menu"><br><b>Power menu</b><br><sub>wlogout</sub></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img src="screenshots/lock.jpg" alt="Lock screen"><br><b>Lock screen</b><br><sub>hyprlock with an animated ASCII logo</sub></td>
    <td align="center" width="50%"><img src="screenshots/login.jpg" alt="Login screen"><br><b>Login screen</b><br><sub>a matching SDDM theme</sub></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img src="screenshots/osd.jpg" alt="Volume and brightness"><br><b>Volume and brightness</b><br><sub>a small popup for the media keys</sub></td>
    <td align="center" width="50%"><img src="screenshots/tray-tailscale.jpg" alt="Tailscale"><br><b>Tailscale</b><br><sub>devices, exit nodes and options, and a notification when a device connects or disconnects</sub></td>
  </tr>
</table>

There are also trays for Wi-Fi, Bluetooth, sound, battery, CPU and memory, and the webcam.

## Requirements

- **Arch Linux**, up to date, with a normal user that can use `sudo`
- **Hyprland 0.57 or newer**: the config is written in Lua, which old versions can't read
- About **3 GB** of free space for the packages on a bare system, and 1.3 GB more for all the wallpapers

The installer gets the packages for you. The lists are in [`packages/`](packages):

| List | What it is |
|---|---|
| [`pacman.txt`](packages/pacman.txt) | Everything needed from the official repos |
| [`aur.txt`](packages/aur.txt) | `wlogout` and `catppuccin-gtk-theme-mocha`, which the GTK theme is built from |
| [`optional.txt`](packages/optional.txt) | Browsers, VSCodium, monitor brightness, fingerprint and webcam support |

## Install

```bash
git clone https://github.com/8ven0m8/Arch_DotFiles.git
cd Arch_DotFiles
./install.sh
```

Run it as your normal user, not with `sudo`. It will:

1. install the packages (with `yay` or `paru` if you have one, otherwise with `makepkg`)
2. copy the config into your home folder, after saving the files it replaces in `~/.config-backup-<date>`
3. turn on Bluetooth and power profiles
4. ask whether you also want the login screen, Firefox, VSCodium and the wallpapers

Then log out, choose **Hyprland** on the login screen, and press `SUPER+W` for a wallpaper.

You can also run one part at a time:

```bash
./install.sh --packages     # only the packages
./install.sh --config       # only the config
./install.sh --login        # the SDDM login screen
./install.sh --firefox      # start Firefox once first
./install.sh --vscodium
./install.sh --swipe        # app icons for workspaces, and a highlight that follows a three-finger swipe
./wallpapers.py Ocean       # only one wallpaper folder
```

### After installing

- **Wi-Fi:** the tray works through NetworkManager. If nothing else manages your network, run `sudo systemctl enable --now NetworkManager`.
- **Login screen:** if another login manager is on, turn it off first, for example `sudo systemctl disable gdm`, then `sudo systemctl enable sddm`. Until the login screen is installed, the theme tray reminds you about it on each change.
- **Google Calendar:** install `gnome-control-center`, then click the clock and choose *Connect Google Calendar*. Calendars from GNOME Calendar show up too.
- **Brave:** choose *Settings > Appearance > Use GTK*.
- **VSCodium:** choose the colour theme called **Desktop**.
- **Screens:** every monitor starts with its best mode. Click the middle of the bar to change the layout or scale.

### By hand

Copy what you want from [`home/`](home), which mirrors a home folder. In `~/.config/waybar/wallpaper.json`, replace `__HOME__` with your home folder. Then run `~/.config/waybar/scripts/themes.py arch` once: it draws the lock screen logo and builds the GTK theme.

### Going back

Copy the files from `~/.config-backup-<date>` back to your home folder. For the login screen, run `sudo ~/.config/sddm-theme/install.sh --undo`.

## Shortcuts

| Keys | What they do |
|---|---|
| `SUPER+Q` | Terminal |
| `SUPER+E` | Files |
| `SUPER+R` | App launcher |
| `SUPER+C` | Close the window |
| `SUPER+F` | Float or tile the window |
| `SUPER+SHIFT+F` | Fullscreen |
| `SUPER+B` | Clipboard history |
| `SUPER+S` | Screenshot of an area |
| `SUPER+/` | Cheat sheet with every shortcut and your own notes |
| `SUPER+M` | Power menu |
| `SUPER+SHIFT+L` | Lock |
| `SUPER+W` | Next wallpaper |
| `SUPER+ALT+W` | Wallpaper tray |
| `SUPER+ALT+T` | Theme tray |
| `SUPER+ALT+D` | Display tray |
| `SUPER+ALT+H` | Hide or show the bar |
| `SUPER+ALT+H` + arrow | Move the bar to that side of the screen (keep holding `H`) |
| `SUPER+ALT+S` | Capture tray |
| `SUPER+ALT+R` | Record the screen, or stop |
| `SUPER+ALT+C` | Copy the text in an area of the screen |
| `SUPER+ALT+P` | Copy a colour from the screen |
| `ALT+TAB` | Switch workspaces, the last used first. Hold `ALT` for previews of them, `SHIFT` goes back |
| `SUPER+1` to `0` | Go to a workspace (with `SHIFT`: move the window there) |
| Three-finger swipe | Next or previous workspace: sideways, or up and down when the bar is at the left or right |

The wallpaper, theme and display trays work with the arrow keys, `Enter` and `Esc`.

**Right-click on the bar:** the clock switches between 12 and 24 hours, the bell toggles do not disturb, Bluetooth, Tailscale and the webcam turn on or off, the sound icon mutes, the wallpaper name shows the next picture, and the Arch logo opens the launcher.

## Make it yours

- **A new theme:** copy a file in `~/.config/waybar/themes`, rename it and change its colours. It shows up in the theme tray.
- **Colours from the wallpaper:** choose the theme called *Camouflage*. It changes with every picture.
- **Cheat sheet notes:** write them in `~/Desktop/commands.txt`, under headings that start with `##`. In `hyprland.lua`, give a shortcut a `description` to name it there.
- **Your wallpapers:** use *Add a folder* in the wallpaper tray. *Link theme* makes a folder bring its theme along.
- **Shortcuts and autostart:** `~/.config/hypr/hyprland.lua`.

## Good to know

- It was made on a Dell XPS 13 Plus (9320). The webcam tray is for laptops whose camera needs libcamera, and the charge limit in the battery tray needs a driver that supports it. The rest isn't tied to that laptop.
- Server mode, in the eye button's tray, keeps the laptop running with the lid closed. It locks and turns the screen off after a minute or when the lid closes, and ends at 10% battery or with a restart.
- `notifications.py` starts swaync and gives it an icon for every installed app. Newly installed apps are picked up at the next login.
- The workspace icons and the swipe highlight come from a small Waybar module in `~/.config/waybar/swipe`; without it there are plain numbers. `install.sh --build` there makes only the icons work. The swipe reads the touchpad, so its installer adds a udev rule that lets your user do that (`install.sh --undo` there takes it back).
- Firefox's new tab page shows the wallpaper that was up when Firefox started.
- A big Firefox update can rename the colours that `firefox-theme/userChrome.css` uses.

## Repo layout

| Path | What it is |
|---|---|
| `home/` | The config, laid out like a home folder |
| `install.sh` | The installer |
| `wallpapers.py`, `wallpapers.json` | Downloads the wallpapers from their sources |
| `packages/` | Package lists |
| `tools/collect.py` | Copies my live config into `home/`, without the private parts and in the Arch theme's colours |
| `tools/dotsync` | Runs that, shows the changes and pushes them |

## Credits

- The wallpapers belong to their artists and aren't stored here. `wallpapers.json` links to each source: [Wallhaven](https://wallhaven.cc) and [walls-catppuccin-mocha](https://github.com/orangci/walls-catppuccin-mocha).
- Colour schemes: [Catppuccin](https://github.com/catppuccin/catppuccin), and [kanagawa.nvim](https://github.com/rebelot/kanagawa.nvim) for the Kanagawa theme. The VSCodium theme is based on Catppuccin's (MIT, see its `LICENSE.txt`).
- The weather comes from [Open-Meteo](https://open-meteo.com), for the city of your time zone.
- The daylight map uses [Natural Earth](https://www.naturalearthdata.com) data.
- The kanji of the Bleach theme are from [Reggae One](https://github.com/fontworks-fonts/Reggae) (SIL Open Font License). Bleach is by Tite Kubo; this is an unofficial fan theme with its own drawings.
- The letters of the One Piece theme are from [Rye](https://github.com/googlefonts/rye) (SIL Open Font License). One Piece is by Eiichiro Oda; this is an unofficial fan theme with its own drawings.
- The letters of the Naruto theme are from [Yuji Boku](https://github.com/Kinutafontfactory/Yuji) (SIL Open Font License). Naruto is by Masashi Kishimoto; this is an unofficial fan theme with its own drawings.
