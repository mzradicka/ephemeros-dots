"""Config schema, validation and persistence for Ephemeros Dots.

The single source of truth is ``~/.config/ephemeros-dots/config.json``.
Every rendered dotfile is a pure function of this file, so the whole rice
(Hyprland Lua + conf, Niri KDL, Waybar, Fuzzel, SwayNC, Kitty, Wlogout,
GTK and the wallpaper) regenerates deterministically from one edit.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
from pathlib import Path

from .palettes import LOOK_DEFAULTS, PALETTES, normalize_hex


class DotsValidationError(ValueError):
    """Raised for any invalid config value; ``field`` names the offender."""

    def __init__(self, field: str, message: str):
        self.field = field
        self.message = message
        super().__init__(f"{field}: {message}" if field else message)


# Fixed command vocabulary (editable values, fixed keys).
COMMANDS: tuple[str, ...] = (
    "terminal",
    "launcher",
    "browser",
    "files",
    "notifications",
    "logout",
    "screenshot",
    "lock",
    "settings",
    "control_center",
)

DEFAULT_COMMANDS: dict[str, str] = {
    "terminal": "kitty",
    "launcher": "fuzzel",
    "browser": "firefox",
    "files": "thunar",
    "notifications": "swaync-client -t -sw",
    "logout": "wlogout",
    "screenshot": 'grim -g "$(slurp)" - | wl-copy',
    "lock": "hyprlock",
    "settings": "ephemeros-dots-settings",
    "control_center": "ephemeros-ui",
}

RANGES: dict[str, tuple[float, float]] = {
    "opacity": (0.6, 1.0),
    "radius": (0, 24),
    "gaps_in": (0, 24),
    "gaps_out": (0, 32),
    "border_size": (1, 4),
}

MOD_TOKENS: tuple[str, ...] = ("Super", "Ctrl", "Alt", "Shift")
MOD_CHOICES: tuple[str, ...] = (
    "Super",
    "Super+Shift",
    "Super+Ctrl",
    "Super+Alt",
    "Super+Ctrl+Shift",
    "Super+Alt+Shift",
)

BIND_FIELDS: tuple[str, ...] = ("id", "label", "mod", "key", "command_key")
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_]*$")


def builtin_actions() -> list[str]:
    """Compositor-native actions usable as a keybind ``command_key``."""
    actions = ["close"]
    actions += [f"workspace-{n}" for n in range(1, 10)]
    actions += [f"move-workspace-{n}" for n in range(1, 10)]
    return actions


def _default_keybinds() -> list[dict]:
    def kb(bid: str, label: str, mod: str, key: str, command_key: str) -> dict:
        return {
            "id": bid,
            "label": label,
            "mod": mod,
            "key": key,
            "command_key": command_key,
        }

    binds = [
        kb("terminal", "Terminal", "Super", "Return", "terminal"),
        kb("launcher", "App Launcher", "Super", "D", "launcher"),
        kb("launcher-alt", "App Launcher (Alt)", "Super", "Space", "launcher"),
        kb("browser", "Browser", "Super", "B", "browser"),
        kb("files", "File Manager", "Super", "E", "files"),
        kb("close", "Close Window", "Super", "Q", "close"),
        kb("screenshot", "Screenshot Region", "Super+Shift", "S", "screenshot"),
        kb("notifications", "Notifications", "Super", "N", "notifications"),
        kb("settings", "Ephemeros Settings", "Super", "Comma", "settings"),
        kb("control-center", "Control Center", "Super+Shift", "C", "control_center"),
        kb("lock", "Lock Screen", "Super+Shift", "L", "lock"),
        kb("logout", "Logout", "Super", "Escape", "logout"),
    ]
    for n in range(1, 10):
        binds.append(
            kb(f"workspace-{n}", f"Workspace {n}", "Super", str(n), f"workspace-{n}")
        )
        binds.append(
            kb(
                f"move-workspace-{n}",
                f"Move to Workspace {n}",
                "Super+Shift",
                str(n),
                f"move-workspace-{n}",
            )
        )
    return binds


def default_config() -> dict:
    """Deep copy of the shipped defaults (nordic-frost look)."""
    return {
        "look": dict(LOOK_DEFAULTS),
        "commands": dict(DEFAULT_COMMANDS),
        "keybinds": _default_keybinds(),
    }


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _validate_mod(mod: object, field: str) -> None:
    if not isinstance(mod, str) or not mod.strip():
        raise DotsValidationError(field, "mod must be a non-empty string")
    tokens = mod.split("+")
    if any(t not in MOD_TOKENS for t in tokens) or len(set(tokens)) != len(tokens):
        raise DotsValidationError(
            field,
            f"invalid modifiers {mod!r}; allowed tokens: {' / '.join(MOD_TOKENS)}",
        )


def validate_config(config: object) -> dict:
    """Validate a full config; raises :class:`DotsValidationError`."""
    if not isinstance(config, dict):
        raise DotsValidationError("", "config must be a JSON object")

    unknown_top = set(config) - {"look", "commands", "keybinds"}
    if unknown_top:
        raise DotsValidationError(
            "", f"unknown section(s): {', '.join(sorted(unknown_top))}"
        )

    look = config.get("look") or {}
    if not isinstance(look, dict):
        raise DotsValidationError("look", "must be a JSON object")
    unknown_look = set(look) - set(LOOK_DEFAULTS)
    if unknown_look:
        raise DotsValidationError(
            "look", f"unknown key(s): {', '.join(sorted(unknown_look))}"
        )
    if look.get("palette") not in PALETTES:
        raise DotsValidationError(
            "look.palette",
            f"unknown palette {look.get('palette')!r}; choices: "
            f"{', '.join(sorted(PALETTES))}",
        )
    for key, (lo, hi) in RANGES.items():
        value = look.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise DotsValidationError(f"look.{key}", "must be a number")
        if not (lo <= value <= hi):
            raise DotsValidationError(
                f"look.{key}", f"must be between {lo} and {hi}"
            )
    if not isinstance(look.get("blur"), bool):
        raise DotsValidationError("look.blur", "must be true or false")
    for key in ("font", "ui_font"):
        value = look.get(key)
        if not isinstance(value, str) or not value.strip():
            raise DotsValidationError(f"look.{key}", "must be a non-empty string")
    if not isinstance(look.get("wallpaper", ""), str):
        raise DotsValidationError("look.wallpaper", "must be a string path")
    accent = look.get("accent", "")
    if accent:
        try:
            normalize_hex(accent)
        except ValueError as exc:
            raise DotsValidationError("look.accent", str(exc)) from None

    commands = config.get("commands") or {}
    if not isinstance(commands, dict):
        raise DotsValidationError("commands", "must be a JSON object")
    unknown_commands = set(commands) - set(COMMANDS)
    if unknown_commands:
        raise DotsValidationError(
            "commands",
            f"unknown key(s): {', '.join(sorted(unknown_commands))}; "
            f"valid: {', '.join(COMMANDS)}",
        )
    missing = set(COMMANDS) - set(commands)
    if missing:
        raise DotsValidationError(
            "commands", f"missing key(s): {', '.join(sorted(missing))}"
        )
    for key in COMMANDS:
        value = commands.get(key)
        if not isinstance(value, str) or not value.strip():
            raise DotsValidationError(
                f"commands.{key}", "must be a non-empty command string"
            )

    keybinds = config.get("keybinds") or []
    if not isinstance(keybinds, list) or not keybinds:
        raise DotsValidationError("keybinds", "must be a non-empty list")
    actions = builtin_actions()
    seen: set[str] = set()
    for i, bind in enumerate(keybinds):
        field = f"keybinds[{i}]"
        if not isinstance(bind, dict):
            raise DotsValidationError(field, "each keybind must be a JSON object")
        fields = set(bind)
        if fields != set(BIND_FIELDS):
            missing_fields = set(BIND_FIELDS) - fields
            extra_fields = fields - set(BIND_FIELDS)
            detail = []
            if missing_fields:
                detail.append(f"missing {', '.join(sorted(missing_fields))}")
            if extra_fields:
                detail.append(f"unknown {', '.join(sorted(extra_fields))}")
            raise DotsValidationError(field, "; ".join(detail))
        bid = bind["id"]
        if not isinstance(bid, str) or not _ID_RE.match(bid):
            raise DotsValidationError(f"{field}.id", f"invalid id {bid!r}")
        if bid in seen:
            raise DotsValidationError(f"{field}.id", f"duplicate id {bid!r}")
        seen.add(bid)
        if not isinstance(bind["label"], str) or not bind["label"].strip():
            raise DotsValidationError(f"{field}.label", "must be a non-empty string")
        _validate_mod(bind["mod"], f"{field}.mod")
        if not isinstance(bind["key"], str) or not _KEY_RE.match(bind["key"]):
            raise DotsValidationError(f"{field}.key", f"invalid key {bind['key']!r}")
        ck = bind["command_key"]
        if ck not in COMMANDS and ck not in actions:
            raise DotsValidationError(
                f"{field}.command_key",
                f"unknown command key {ck!r}; use a command "
                f"({', '.join(COMMANDS)}) or builtin action "
                f"({', '.join(actions)})",
            )
    return config


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def config_path_for(home: str | Path | None = None) -> Path:
    base = Path(home) if home else Path.home()
    return base / ".config" / "ephemeros-dots" / "config.json"


def deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_config(path: str | Path, *, create: bool = True) -> dict:
    """Load + validate config; merges defaults, creates the file if absent."""
    p = Path(path)
    if not p.exists():
        config = default_config()
        if create:
            save_config(config, p)
        return config
    raw = json.loads(p.read_text(encoding="utf-8") or "{}")
    if not isinstance(raw, dict):
        raise DotsValidationError("", "config root must be a JSON object")
    merged = deep_merge(default_config(), raw)
    return validate_config(merged)


def save_config(config: dict, path: str | Path) -> None:
    """Validate and atomically write the config (tmp file + rename)."""
    validate_config(config)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".config-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(config, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------------------
# Typed accessors / mutators
# ---------------------------------------------------------------------------

_NUMERIC_KEYS: dict[str, type] = {
    "look.opacity": float,
    "look.radius": int,
    "look.gaps_in": int,
    "look.gaps_out": int,
    "look.border_size": int,
}


def parse_value(dotted: str, raw: object) -> object:
    """Parse and sanity-check a ``section.key`` value from CLI/GUI input."""
    if dotted.count(".") != 1:
        raise DotsValidationError(dotted, "expected a section.key path")
    if dotted in _NUMERIC_KEYS:
        kind = _NUMERIC_KEYS[dotted]
        try:
            value = kind(raw)
        except (TypeError, ValueError):
            raise DotsValidationError(
                dotted, f"expected {'an integer' if kind is int else 'a number'}"
            ) from None
        lo, hi = RANGES[dotted.split(".", 1)[1]]
        if not (lo <= value <= hi):
            raise DotsValidationError(dotted, f"must be between {lo} and {hi}")
        return value
    if dotted == "look.blur":
        text = str(raw).strip().lower()
        if text in ("true", "1", "yes", "on"):
            return True
        if text in ("false", "0", "no", "off"):
            return False
        raise DotsValidationError("look.blur", "expected true or false")
    if dotted == "look.palette":
        if raw not in PALETTES:
            raise DotsValidationError(
                "look.palette",
                f"unknown palette {raw!r}; choices: {', '.join(sorted(PALETTES))}",
            )
        return raw
    if dotted == "look.accent":
        if str(raw).strip() == "":
            return ""
        try:
            return normalize_hex(raw)
        except ValueError as exc:
            raise DotsValidationError("look.accent", str(exc)) from None
    if dotted in ("look.font", "look.ui_font"):
        value = str(raw).strip()
        if not value:
            raise DotsValidationError(dotted, "must be a non-empty string")
        return value
    if dotted == "look.wallpaper":
        return str(raw)
    if dotted.startswith("commands."):
        key = dotted.split(".", 1)[1]
        if key not in COMMANDS:
            raise DotsValidationError(
                dotted, f"unknown command; valid: {', '.join(COMMANDS)}"
            )
        value = str(raw).strip()
        if not value:
            raise DotsValidationError(dotted, "must be a non-empty command string")
        return value
    raise DotsValidationError(dotted, "unknown config key")


def set_config_value(config: dict, dotted: str, raw: object) -> object:
    """Set ``section.key`` after parsing; returns the parsed value."""
    if dotted.count(".") != 1:
        raise DotsValidationError(dotted, "expected a section.key path")
    section, key = dotted.split(".", 1)
    value = parse_value(dotted, raw)
    target = config.setdefault(section, {})
    if not isinstance(target, dict):
        raise DotsValidationError(section, "must be a JSON object")
    target[key] = value
    return value


def get_config_value(config: dict, dotted: str) -> object:
    if dotted.count(".") != 1:
        raise DotsValidationError(dotted, "expected a section.key path")
    section, key = dotted.split(".", 1)
    target = config.get(section)
    if not isinstance(target, dict) or key not in target:
        raise DotsValidationError(dotted, "unknown config key")
    return target[key]


def get_bind(config: dict, bind_id: str) -> dict | None:
    for bind in config.get("keybinds", []):
        if bind.get("id") == bind_id:
            return bind
    return None


def set_bind_value(
    config: dict,
    bind_id: str,
    mod: str,
    key: str,
    command_key: str,
) -> dict:
    """Update an existing keybind; validates all four fields."""
    bind = get_bind(config, bind_id)
    if bind is None:
        raise DotsValidationError(
            "keybinds", f"unknown bind id {bind_id!r}; use `bind list` to see ids"
        )
    _validate_mod(mod, "keybinds.mod")
    if not isinstance(key, str) or not _KEY_RE.match(key):
        raise DotsValidationError("keybinds.key", f"invalid key {key!r}")
    if command_key not in COMMANDS and command_key not in builtin_actions():
        raise DotsValidationError(
            "keybinds.command_key",
            f"unknown command key {command_key!r}; use a command "
            f"({', '.join(COMMANDS)}) or builtin action",
        )
    bind["mod"] = mod
    bind["key"] = key
    bind["command_key"] = command_key
    return bind
