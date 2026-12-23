#!/usr/bin/env bash
# puts Sliver's login screen in place, or takes it away again
#   sudo bash install.sh            use it from the next login on
#   sudo bash install.sh --remove   back to the login screen from before
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run this with sudo: the login screen belongs to the system." >&2; exit 1; }
from=$(dirname "$(readlink -f "$0")"); to=/usr/share/sddm/themes/sliver; conf=/etc/sddm.conf.d/sliver.conf
if [[ ${1:-} == --remove ]]; then
    rm -f -- "$conf"; rm -rf -- /usr/share/sddm/themes/sliver
    echo "Removed. The next login uses the screen from before."; exit 0
fi
for f in Main.qml Plate.qml Slab.qml metadata.desktop theme.conf background.jpg art/panel.png art/figure.png; do
    [[ -s $from/$f ]] || { echo "Missing $f, nothing was changed." >&2; exit 1; }
done
install -d -m 755 "$to" "$to/art" /etc/sddm.conf.d
install -m 644 "$from"/*.qml "$from/metadata.desktop" "$from/theme.conf" "$from/background.jpg" "$to/"
install -m 644 "$from"/art/*.png "$to/art/"
printf '[Theme]\nCurrent=sliver\n' > "$conf"; chmod 644 "$conf"
echo "Done. You will see it the next time you log out or start the computer."
