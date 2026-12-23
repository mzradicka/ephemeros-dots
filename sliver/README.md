# Ephemeros dots: Sliver

A lighter [Lucid](https://github.com/Sn3akyy1/lucid) with two cyberpunk looks next to its own:
an inked night city, all rough metal, torn paint and cables, and a neon one of cut black glass.
Same bar, launcher, settings, power menu and file manager; panels are only built while you use
them.

![The desktop](screenshots/desktop.jpg)
![The launcher](screenshots/launcher.jpg)
![Bar and dock](screenshots/bar-and-dock.png)
![Widgets](screenshots/widgets.jpg)
![Neon 2077](screenshots/neon-launcher.jpg)
![Neon desktop](screenshots/neon-desktop.jpg)
![Lucid in Nord](screenshots/lucid-nord.jpg)
![The menu](screenshots/menu.jpg)

## Install

Sliver is built from an installed Lucid **1.21.2**, the version in this repository, and sits
next to it: Lucid's own files are only read.

```sh
git clone --depth 1 https://github.com/mzradicka/ephemeros-dots.git
cd ephemeros-dots
./lucid/install.sh                # Lucid itself, if you do not have it yet
./install.sh                      # Sliver, into ~/.config/sliver
~/.config/sliver/bin/sliver on    # switch to it
```

`sliver off` brings back the desktop you had, with its theme and wallpaper. With another
version of Lucid the build may stop with a message; nothing is changed then.

## The looks

In the `Super` menu type `look`, or open Settings > Theme. From a terminal:

```sh
~/.config/sliver/bin/sliver look city     # inked: the Cyberpunk theme
~/.config/sliver/bin/sliver look neon     # Neon 2077
~/.config/sliver/bin/sliver look lucid    # the original, in the theme you last had
~/.config/sliver/bin/sliver look nord     # or in the one you name
```

The cyberpunk looks and Lucid each keep their own corners, font, icons and glass; size, layout
and hiding are shared. Every theme takes its wallpaper from its own folder, such as
`~/Pictures/wallpapers/cyberpunk` and `~/Pictures/wallpapers/neon`. No wallpapers come with it,
so the ones in the screenshots are not included, but `sliver neonwall <picture>` turns one of
yours neon. That needs `python-numpy` and `python-pillow`.

## Keys

All of Lucid's keys work, and `Super + /` lists them. New here:

| Keys | |
|---|---|
| `Super + A` | top bar: always there, or hiding by itself |
| `Super + Shift + A` | the same for the dock (also in its right-click menu) |

While hiding, both still show on an empty workspace.

## What differs from Lucid

- The bar's panels and the workspace overview are built when opened and dropped 12 seconds
  after closing. Widgets, desktop icons and the always-on display load only if you switch
  them on. On the laptop it was made on, the shell uses about 275 MB instead of 380 to 410.
- Windows meet edge to edge. One alone on its workspace has no border and fills everything.
- The artwork comes with the Cyberpunk and Neon 2077 themes; every other theme is plain
  Lucid. Settings > General > "Night City artwork" turns it off. `draw.py` and `draw_neon.py`
  draw it.
- Settings pages are let go a few seconds after you leave them, and the window soon after it
  is closed.
- Apps the icon set does not know get their own icon inked onto the same metal tile.
- 85% interface size, a detached dock, a launcher that grows out of the bottom edge. All of
  it can be changed in Settings.
- `Super + 1..0` always leaves a special workspace (Spotify, the scratchpad).
- Open and save dialogs are GTK's, so Lumen loads only when you open it.
- Lucid's updater is left out, as it would write over Sliver. To update, run
  `install.sh` again; your settings are kept.

Your own Hyprland lines go in `~/.config/sliver/hypr/user.lua`.

## Login screen

`install.sh` prepares a matching SDDM theme from your current look and wallpaper. Putting it in place
needs sudo:

```sh
~/.config/sliver/bin/sliver login                      # use it, in the look you have on
sudo bash ~/.config/sliver/sddm/install.sh --remove    # back to the old one
```

Try it first without logging out:
`sddm-greeter-qt6 --test-mode --theme ~/.config/sliver/sddm`

## Remove it

```sh
~/.config/sliver/bin/sliver off
rm -r ~/.config/sliver ~/.local/state/sliver
```

## Credits

Everything underneath is [Lucid](https://github.com/Sn3akyy1/lucid) by Sn3akyy1, MIT
licensed; Sliver is under the same licence. Some ideas come from
[Caelestia](https://github.com/caelestia-dots/shell). Not affiliated with either project,
nor with CD Projekt Red.
