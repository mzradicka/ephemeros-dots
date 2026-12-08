#!/usr/bin/env bash
# install.sh — Ephemeros Dots installer
#
# Creates a dedicated virtualenv, installs the ephemeros-dots package into
# it, links the ephemeros-dotsctl / ephemeros-dots-settings entry points
# into --bin-dir and (unless --no-gui) installs the settings .desktop file.
# With --apply it then renders + deploys the rice via ephemeros-dotsctl.
#
# Usage:
#   ./install.sh [--dry-run] [--apply]
#                [--compositor auto|hyprland|niri|both]
#                [--palette nordic-frost|editorial-light|terracotta-warm|midnight-indigo]
#                [--bin-dir DIR] [--prefix DIR] [--no-gui]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

DRY_RUN=0
APPLY=0
COMPOSITOR="auto"
PALETTE=""
BIN_DIR="${HOME}/.local/bin"
PREFIX="${HOME}/.local/share/ephemeros-dots"
NO_GUI=0

usage() {
    sed -n '2,15p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

need_value() {
    if [[ $# -lt 2 ]]; then
        echo "error: $1 needs a value" >&2
        exit 2
    fi
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run)   DRY_RUN=1 ;;
        --apply)     APPLY=1 ;;
        --compositor)
            need_value "$@"
            COMPOSITOR="$2"
            shift
            ;;
        --palette)
            need_value "$@"
            PALETTE="$2"
            shift
            ;;
        --bin-dir)
            need_value "$@"
            BIN_DIR="$2"
            shift
            ;;
        --prefix)
            need_value "$@"
            PREFIX="$2"
            shift
            ;;
        --no-gui)    NO_GUI=1 ;;
        -h|--help)   usage; exit 0 ;;
        *)
            echo "error: unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
    shift
done

case "$COMPOSITOR" in
    auto|hyprland|niri|both) ;;
    *)
        echo "error: invalid --compositor '$COMPOSITOR' (auto|hyprland|niri|both)" >&2
        exit 2
        ;;
esac

if [[ -n "$PALETTE" ]]; then
    case "$PALETTE" in
        nordic-frost|editorial-light|terracotta-warm|midnight-indigo) ;;
        *)
            echo "error: invalid --palette '$PALETTE'" >&2
            echo "       choices: nordic-frost | editorial-light | terracotta-warm | midnight-indigo" >&2
            exit 2
            ;;
    esac
fi

VENV_DIR="${PREFIX}/venv"
DESKTOP_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/applications"
DESKTOP_SRC="${SCRIPT_DIR}/system/desktop/ephemeros-dots-settings.desktop"
DESKTOP_DST="${DESKTOP_DIR}/ephemeros-dots-settings.desktop"
GUI_LABEL="no (settings GUI skipped)"
[[ "$NO_GUI" -eq 0 ]] && GUI_LABEL="yes (ephemeros-dots-settings + .desktop)"

if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "ephemeros-dots install — dry run (nothing will be written)"
    echo "  prefix      : ${PREFIX}"
    echo "  venv        : ${VENV_DIR}"
    echo "  bin dir     : ${BIN_DIR}"
    echo "  compositor  : ${COMPOSITOR}"
    echo "  palette     : ${PALETTE:-<config default>}"
    echo "  gui         : ${GUI_LABEL}"
    echo "  plan        :"
    echo "    - python3 -m venv ${VENV_DIR}"
    if [[ "$NO_GUI" -eq 0 ]]; then
        echo "    - pip install '${SCRIPT_DIR}[gui]'"
    else
        echo "    - pip install '${SCRIPT_DIR}'"
    fi
    echo "    - ln -sfn ${VENV_DIR}/bin/ephemeros-dotsctl ${BIN_DIR}/ephemeros-dotsctl"
    if [[ "$NO_GUI" -eq 0 ]]; then
        echo "    - ln -sfn ${VENV_DIR}/bin/ephemeros-dots-settings ${BIN_DIR}/ephemeros-dots-settings"
        echo "    - install .desktop -> ${DESKTOP_DST}"
    fi
    if [[ "$APPLY" -eq 1 ]]; then
        echo "    - ephemeros-dotsctl apply --compositor ${COMPOSITOR}${PALETTE:+ --palette ${PALETTE}}"
    else
        echo "    - (no apply; run '${BIN_DIR}/ephemeros-dotsctl apply' yourself)"
    fi
    exit 0
fi

echo "==> Creating virtualenv at ${VENV_DIR}"
mkdir -p "${PREFIX}"
if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
    python3 -m venv "${VENV_DIR}"
fi

echo "==> Installing ephemeros-dots into the venv"
if [[ "$NO_GUI" -eq 0 ]]; then
    if ! "${VENV_DIR}/bin/pip" install --quiet "${SCRIPT_DIR}[gui]"; then
        echo "warning: '[gui]' extras failed (offline?); installing core only" >&2
        "${VENV_DIR}/bin/pip" install --quiet "${SCRIPT_DIR}"
    fi
else
    "${VENV_DIR}/bin/pip" install --quiet "${SCRIPT_DIR}"
fi

echo "==> Linking entry points into ${BIN_DIR}"
mkdir -p "${BIN_DIR}"
ln -sfn "${VENV_DIR}/bin/ephemeros-dotsctl" "${BIN_DIR}/ephemeros-dotsctl"
if [[ "$NO_GUI" -eq 0 ]]; then
    ln -sfn "${VENV_DIR}/bin/ephemeros-dots-settings" "${BIN_DIR}/ephemeros-dots-settings"

    echo "==> Installing desktop entry -> ${DESKTOP_DST}"
    mkdir -p "${DESKTOP_DIR}"
    sed "s|^Exec=.*|Exec=${BIN_DIR}/ephemeros-dots-settings|" \
        "${DESKTOP_SRC}" > "${DESKTOP_DST}"
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "${DESKTOP_DIR}" || true
    fi
fi

echo "==> Installed:"
echo "    ${BIN_DIR}/ephemeros-dotsctl"
if [[ "$NO_GUI" -eq 0 ]]; then
    echo "    ${BIN_DIR}/ephemeros-dots-settings"
fi

if [[ "$APPLY" -eq 1 ]]; then
    echo "==> Applying rice (compositor: ${COMPOSITOR})"
    CTL_ARGS=(apply --compositor "${COMPOSITOR}")
    if [[ -n "$PALETTE" ]]; then
        CTL_ARGS+=(--palette "${PALETTE}")
    fi
    "${BIN_DIR}/ephemeros-dotsctl" "${CTL_ARGS[@]}"
    echo "==> Done. Press Super+Comma to open the settings GUI."
else
    echo "==> Done. Apply the rice with: ${BIN_DIR}/ephemeros-dotsctl apply"
fi
