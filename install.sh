#!/usr/bin/env bash
# Installs Ephemeros dots for you, next to the Lucid they are built from.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ ! -f $HOME/.config/quickshell/shell.qml || ! -d $HOME/.config/lucid ]]; then
    echo "Lucid comes first. Install it with:  $here/lucid/install.sh" >&2
    echo "Then run this again." >&2; exit 1
fi
exec bash "$here/sliver/install.sh"
