#!/usr/bin/env bash
# Builds Sliver from the Lucid installed here into ~/.config/sliver. Lucid's own
# files are only read. Running it again rebuilds and keeps everything you set.
set -euo pipefail
from="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; to="$HOME/.config/sliver"; state="$HOME/.local/state/sliver"
look=night-city-1
[[ -f $HOME/.config/quickshell/shell.qml && -d $HOME/.config/lucid ]] || { echo "Lucid is not installed here; Sliver is built from it." >&2; exit 1; }

# the shell holds the lock screen: restarting it under a locked screen would strand it
if [[ $(qs -p "$to/shell" ipc call lock isLocked 2>/dev/null) == true ]]; then echo "The screen is locked; unlock it first." >&2; exit 1; fi

stage=$(mktemp -d); trap 'rm -rf "$stage"' EXIT
made_for=1.21.2; have=$(tr -d '[:space:]' < "$HOME/.config/quickshell/VERSION" 2>/dev/null || echo unknown)
if ! python3 -I "$from/build.py" "$HOME" "$stage"; then
    echo "Sliver could not be built, and nothing was changed. It is made for Lucid $made_for; Lucid $have is installed." >&2; exit 1
fi

# what you changed in Sliver so far wins over the fresh copy
keep=(shell/lucidprefs/prefs.json shell/luciddocks/{pinned,usage,wallpaper}.json shell/lucidkeys/state.json
    shell/lucidmoji/{config,state}.json shell/lucidbar/{blur,clock_reminders,mpris_shazam}.json
    shell/luciddesktop/icons.json shell/lucidwidgets/widgets.json lucid/keybinds.json lucid/wallpaper-outputs.conf
    lucid/wallpaper-transition.conf hypr/lucid-{glass,monitors,settings,specials,startup}.lua)
if [[ -f $to/shell/lucidprefs/prefs.json ]]; then
    for f in "${keep[@]}"; do [[ -f $to/$f ]] && cp -p "$to/$f" "$stage/$f"; done
    # a new look replaces the settings that make up the old one, once
    if [[ $(cat "$state/look" 2>/dev/null) != "$look" ]]; then
        python3 - "$stage/shell/lucidprefs/prefs.json" "$from/seed/prefs.json" <<'PY'
import json, sys
prefs, seed = (json.load(open(p)) for p in sys.argv[1:3])
prefs.update(seed)
json.dump(prefs, open(sys.argv[1], "w"), indent=4)
PY
        printf '{\n    "value": 0\n}\n' > "$stage/shell/lucidbar/blur.json"
    fi
elif [[ -f $to/settings.json ]]; then   # the first, from-scratch Sliver: set it aside
    mkdir -p "$state/first-version"
    for f in shell themes settings.json; do [[ -e $to/$f ]] && mv "$to/$f" "$state/first-version/"; done
fi

# once: a window alone goes edge to edge, and two keys for hiding the dock and the
# bar. done to the kept files, and never again, so what you change later stays
if [[ ! -f $state/layout-1 ]]; then
    python3 - "$stage" <<'PY'
import json, os, re, sys
p = os.path.join(sys.argv[1], "hypr/lucid-settings.lua")
t = open(p).read() if os.path.exists(p) else "return {\n    options = {\n    },\n}\n"
if not re.search(r"^\s*solo\s*=", t, re.M): t = t.replace("return {\n", "return {\n    solo = true,\n", 1)
open(p, "w").write(t)
p = os.path.join(sys.argv[1], "shell/lucidprefs/prefs.json"); d = json.load(open(p))
own = json.loads(d.get("hyprOptions") or "{}"); own.setdefault("lucid.solo", True); d["hyprOptions"] = json.dumps(own)
json.dump(d, open(p, "w"), indent=4, ensure_ascii=False)
p = os.path.join(sys.argv[1], "lucid/keybinds.json"); d = json.load(open(p)); used = {b.get("keys", "").replace(" ", "").lower() for b in d["binds"]}
for id, keys, desc, what in (("dock-autohide", "SUPER + SHIFT + A", "Dock: always there, or hide by itself", "dock"), ("bar-autohide", "SUPER + A", "Top bar: always there, or hide by itself", "bar")):
    if keys.replace(" ", "").lower() not in used and all(b.get("id") != id for b in d["binds"]):
        d["binds"].append({"id": id, "keys": keys, "desc": desc, "category": "Lucid", "type": "exec", "cmd": f"qs -p ~/.config/sliver/shell ipc call {what} autohide"})
json.dump(d, open(p, "w"), indent=2, ensure_ascii=False)
PY
fi

# once more: both hide by themselves, the bar has the easier key, and it stands a
# little off the windows while it is kept visible
if [[ ! -f $state/layout-2 ]]; then
    python3 - "$stage" <<'PY'
import json, os, sys
p = os.path.join(sys.argv[1], "shell/lucidprefs/prefs.json"); d = json.load(open(p))
d["barAutoHide"] = d["dockAutoHide"] = d["dockDynamicHide"] = True
if not d.get("shellGap"): d["shellGap"] = 6
json.dump(d, open(p, "w"), indent=4, ensure_ascii=False)
p = os.path.join(sys.argv[1], "lucid/keybinds.json"); d = json.load(open(p))
swap = {("dock-autohide", "SUPER + A"): "SUPER + SHIFT + A", ("bar-autohide", "SUPER + SHIFT + A"): "SUPER + A"}
for b in d["binds"]: b["keys"] = swap.get((b.get("id"), b.get("keys")), b.get("keys"))
json.dump(d, open(p, "w"), indent=2, ensure_ascii=False)
PY
fi

# the bar's pieces keep their size under the pointer
if [[ ! -f $state/layout-4 ]]; then
    python3 - "$stage/shell/lucidprefs/prefs.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1])); d["barHoverGrow"] = 0
if d.get("lockBlur") == 50: d["lockBlur"] = 8; d["lockDim"] = 48   # the drawing shows on the lock screen
json.dump(d, open(sys.argv[1], "w"), indent=4, ensure_ascii=False)
PY
fi

# copied over the old files, never removed first: Hyprland reloads the moment
# its config changes, and must not find a file missing
# the shell reloads on every changed file too, so it waits outside meanwhile
again=0
if qs -p "$to/shell" ipc show >/dev/null 2>&1; then again=1; qs kill -p "$to/shell" >/dev/null 2>&1; sleep 1; fi
mkdir -p "$to" "$state"
cp -rT "$stage" "$to"
echo "$look" > "$state/look"; touch "$state"/layout-{1,2,3,4}
mkdir -p "$to/bin" "$to/seed"
[[ -d $state/first-version ]] && for f in binds specials; do [[ -f $to/hypr/$f.lua ]] && mv "$to/hypr/$f.lua" "$state/first-version/"; done
# a copy of the builder, so it can be run again from here; run from here, it is that copy
own=1; [[ $from -ef $to ]] && own=0
if (( own )); then cp "$from/bin/sliver" "$to/bin/"; cp -r "$from/seed/"* "$to/seed/"; mkdir -p "$to/qml"; cp "$from/qml/"* "$to/qml/"; fi
# the login screen is made ready here; sddm/install.sh puts it in place, with sudo
mkdir -p "$to/sddm/art"; if (( own )); then cp "$from/sddm/"*.* "$to/sddm/"; fi
art=grit; [[ $(cat "$HOME/.cache/current_theme" 2>/dev/null) == neon ]] && art=neon
cp "$from/seed/$art/"{panel,figure,strip,field,slab-d,slab-y,slab-r}.png "$to/sddm/art/"
sed -i '/^\(yellow\|red\|bone\|dim\)=/d' "$to/sddm/theme.conf"
[[ $art == neon ]] && printf 'yellow=#fcee0a\nred=#ff2f5e\nbone=#d6f4ff\ndim=#7fa3b5\n' >> "$to/sddm/theme.conf"
wall=$(cat "$HOME/.cache/current_wallpaper" 2>/dev/null || true)
if [[ -f $wall ]]; then magick "${wall}[0]" -resize 1920x1080^ -gravity center -extent 1920x1080 -quality 88 "$to/sddm/background.jpg" 2>/dev/null || true; fi
if (( own )); then cp "$from/build.py" "$from/draw.py" "$from/draw_neon.py" "$from/neon_wall.py" "$from/install.sh" "$from/README.md" "$to/"; fi

mkdir -p "$HOME/Pictures/wallpapers/"{cyberpunk,neon}
# Hyprland reloads at the first changed file, and can miss the ones after it
if (( again )); then hyprctl reload >/dev/null 2>&1 || true; "$to/bin/sliver" start; fi
echo "Installed. Switch to it with: $to/bin/sliver on"
