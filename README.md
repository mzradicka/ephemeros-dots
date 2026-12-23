<div align="center">

# Ephemeros dots

**A light cyberpunk desktop for Hyprland: inked and gritty, neon, or the original Lucid.**

[![Release](https://img.shields.io/github/v/release/mzradicka/ephemeros-dots?style=flat-square&label=release&labelColor=140d1c&color=e3d22e)](https://github.com/mzradicka/ephemeros-dots/releases/latest)
[![License](https://img.shields.io/badge/license-MIT-a82238?style=flat-square&labelColor=140d1c)](LICENSE)
[![Hyprland](https://img.shields.io/badge/Hyprland-Quickshell-e3d22e?style=flat-square&labelColor=140d1c)](https://hypr.land)

<img src="sliver/screenshots/launcher.jpg" alt="The launcher over an inked night city">

</div>

A fork of [Lucid](https://github.com/Sn3akyy1/lucid) with the same bar, launcher, settings,
power menu and file manager, drawn anew and made lighter: about 275 MB instead of 380 to 410
on the laptop it was made on.

| | |
|:--:|:--:|
| ![Night City](sliver/screenshots/desktop.jpg) | ![Neon 2077](sliver/screenshots/neon-launcher.jpg) |
| **Night City**: rough metal, torn paint, ink | **Neon 2077**: cut black glass, yellow, cyan, red |
| ![Lucid](sliver/screenshots/lucid-nord.jpg) | ![The menu](sliver/screenshots/menu.jpg) |
| **Lucid**: all the original themes, here Nord | Looks and more in the `Super` menu |
| ![Widgets](sliver/screenshots/widgets.jpg) | ![Neon clock](sliver/screenshots/neon-clock.jpg) |
| Widgets, loaded only if you switch them on | The clock panel in neon |

## Install

For Arch Linux with Hyprland 0.55 or newer.

```sh
git clone --depth 1 https://github.com/mzradicka/ephemeros-dots.git
cd ephemeros-dots
./lucid/install.sh                # Lucid first, if you do not have it yet
./install.sh
~/.config/sliver/bin/sliver on
```

Have Lucid 1.21.2 already? Take the package from the
[latest release](https://github.com/mzradicka/ephemeros-dots/releases/latest) instead:

```sh
sudo pacman -U ephemeros-dots-*.pkg.tar.zst
ephemeros-dots install
ephemeros-dots on
```

`sliver off`, or `ephemeros-dots off`, brings back the desktop you had.

## Good to know

- Switch looks in the `Super` menu (type `look`), in Settings > Theme, or with
  `sliver look city`, `neon` or `lucid`.
- `Super + A` hides or keeps the top bar, `Super + Shift + A` the dock. `Super + /` lists
  every other key.
- Windows meet edge to edge; one on its own fills the screen without a border.
- A matching login screen comes along. It needs sudo, so it is a
  [step of its own](sliver/README.md#login-screen).
- The [full guide](sliver/README.md) has everything else, removing it included.

## What is where

| Folder | |
|---|---|
| [`sliver`](sliver) | these dots: the builder, artwork, login screen and guide |
| [`lucid`](lucid) | Lucid 1.21.2, unchanged |
| [`packaging`](packaging) | the Arch package |

## Credits

Made by [mzradicka](https://github.com/mzradicka) on top of
[Lucid](https://github.com/Sn3akyy1/lucid) by Sn3akyy1 and its contributors, with ideas from
[Caelestia](https://github.com/caelestia-dots/shell). MIT licensed. Not affiliated with
either project, nor with CD Projekt Red.
