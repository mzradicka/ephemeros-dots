"""Live-reload triggers for whatever compositor/shell is running.

Every step is best-effort: headless, offline or socket-less environments
simply report ``skipped`` instead of crashing.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def detect(env: dict | None = None) -> dict[str, bool]:
    """Detect the active compositor(s) from their environment sockets."""
    e = os.environ if env is None else (env or {})
    return {
        "hyprland": bool(e.get("HYPRLAND_INSTANCE_SIGNATURE")),
        "niri": bool(e.get("NIRI_SOCKET")),
    }


def wallpaper_target(config: dict, home: str | Path | None = None) -> str:
    """Wallpaper path for swww: explicit look.wallpaper or the rendered one."""
    look = config.get("look", {}) if isinstance(config, dict) else {}
    custom = str(look.get("wallpaper") or "").strip()
    if custom:
        return os.path.expanduser(custom)
    base = Path(home) if home else Path.home()
    return str(Path.home() if home is None else base) + (
        "/.config/ephemeros-dots/wallpaper.png"
    )


def _run(
    cmd: list[str],
    env: dict | None,
    timeout: float = 8.0,
) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout, env=env
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _spawn(cmd: list[str], env: dict | None) -> bool:
    try:
        subprocess.Popen(
            cmd,
            env=env,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except OSError:
        return False


def _run_env(env: dict | None, home: str | Path | None) -> dict | None:
    """Process env for subprocesses: inherit, or a sane minimal overlay."""
    if env is None:
        return None
    merged = dict(env)
    merged.setdefault("PATH", os.environ.get("PATH", "/usr/bin:/bin"))
    merged.setdefault("HOME", str(Path(home) if home else Path.home()))
    return merged


def reload_all(
    config: dict,
    *,
    env: dict | None = None,
    dry_run: bool = False,
    home: str | Path | None = None,
) -> dict[str, str]:
    """Best-effort reload of compositor config + shell components."""
    compositors = detect(env)
    active = compositors["hyprland"] or compositors["niri"]
    run_env = _run_env(env, home)
    statuses: dict[str, str] = {}

    if dry_run:
        statuses["hyprland"] = (
            "planned" if compositors["hyprland"] else "skipped"
        )
        statuses["niri"] = "planned" if compositors["niri"] else "skipped"
        statuses["waybar"] = "planned" if active else "skipped"
        statuses["swaync"] = "planned" if active else "skipped"
        statuses["swww"] = "planned" if active else "skipped"
        return statuses

    # --- compositor config reload ---
    if compositors["hyprland"]:
        res = _run(["hyprctl", "reload"], run_env)
        statuses["hyprland"] = (
            "reloaded" if res is not None and res.returncode == 0 else "failed"
        )
    else:
        statuses["hyprland"] = "skipped"

    if compositors["niri"]:
        res = _run(["niri", "msg", "action", "load-config-file"], run_env)
        statuses["niri"] = (
            "reloaded" if res is not None and res.returncode == 0 else "failed"
        )
    else:
        statuses["niri"] = "skipped"

    # --- waybar: restart so both config.jsonc and style.css are fresh ---
    res = _run(["pgrep", "-x", "waybar"], run_env)
    waybar_running = res is not None and res.returncode == 0
    if waybar_running:
        _run(["pkill", "-x", "waybar"], run_env)
        statuses["waybar"] = (
            "restarted" if _spawn(["waybar"], run_env) else "stopped"
        )
    elif active and shutil.which("waybar"):
        statuses["waybar"] = (
            "spawned" if _spawn(["waybar"], run_env) else "failed"
        )
    else:
        statuses["waybar"] = "skipped"

    # --- swaync: reload config + css, or start the daemon ---
    res = _run(["swaync-client", "-rs"], run_env)
    if res is not None and res.returncode == 0:
        _run(["swaync-client", "-R"], run_env)
        statuses["swaync"] = "reloaded"
    elif active and shutil.which("swaync"):
        statuses["swaync"] = (
            "spawned" if _spawn(["swaync"], run_env) else "failed"
        )
    else:
        statuses["swaync"] = "skipped"

    # --- awww/swww: refresh the wallpaper if the daemon is up ---
    wp = wallpaper_target(config, home)
    wb = "awww" if shutil.which("awww") else ("swww" if shutil.which("swww") else "")
    res = _run([wb, "query"], run_env) if wb else None
    if res is not None and res.returncode == 0:
        img = _run(
            [
                wb,
                "img",
                wp,
                "--resize=crop",
                "--transition-type=grow",
                "--transition-duration=800",
            ],
            run_env,
        )
        statuses["swww"] = (
            "reloaded" if img is not None and img.returncode == 0 else "failed"
        )
    else:
        statuses["swww"] = "skipped"

    return statuses
