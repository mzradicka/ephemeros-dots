"""``ephemeros-dotsctl`` — terminal control plane for the Ephemeros rice.

Every subcommand funnels through the same pipeline:
load config -> (edit) -> save -> render -> stow-deploy -> live reload.
With ``--json`` a single-line envelope is printed:
``{"ok": true|false, "command": "...", "data"|"error": ..., "code": ...}``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from . import reload as live_reload
from . import renderers, stow
from .palettes import PALETTES
from .schema import (
    COMMANDS,
    DotsValidationError,
    builtin_actions,
    config_path_for,
    load_config,
    parse_value,
    save_config,
    set_bind_value,
    set_config_value,
)

CODE_OK = "ok"
CODE_VALIDATION = "validation"
CODE_ERROR = "error"

COMPOSITOR_CHOICES = ("auto", "hyprland", "niri", "both")


# ---------------------------------------------------------------------------
# Shared apply pipeline (also used by the PySide6 settings GUI)
# ---------------------------------------------------------------------------

def run_apply(
    config: dict,
    *,
    home: str | Path,
    state_dir: str | Path,
    render_root: str | Path | None = None,
    compositor: str = "auto",
    dry_run: bool = False,
    do_reload: bool = True,
    reload_env: dict | None = None,
) -> dict:
    """Render -> deploy -> live-reload; returns a summary dict."""
    if render_root is None:
        render_root = renderers.rendered_tree(home)
    pal = renderers.effective_palette(config)
    packages = stow.compositor_packages(compositor)

    if dry_run:
        rels = renderers.plan_files(config, pal)
        deploy_result = stow.deploy(
            render_root, home, state_dir, rels=rels, packages=packages, dry_run=True
        )
        return {
            "palette": pal.id,
            "render_dir": str(render_root),
            "plan": rels,
            "deploy": deploy_result,
            "reload": {},
        }

    written = renderers.render_all(config, render_root, pal=pal)
    deploy_result = stow.deploy(render_root, home, state_dir, packages=packages)
    reloads = (
        live_reload.reload_all(config, env=reload_env, home=home) if do_reload else {}
    )
    return {
        "palette": pal.id,
        "render_dir": str(render_root),
        "rendered": len(written),
        "deploy": deploy_result,
        "reload": reloads,
    }


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------

def _add_common_flags(parser: argparse.ArgumentParser, suppress: bool = False) -> None:
    """Shared global flags; subparsers use SUPPRESS so they never clobber."""
    d = argparse.SUPPRESS if suppress else None
    parser.add_argument("--json", action="store_true", help="print a single-line JSON envelope", default=d)
    parser.add_argument("--dry-run", action="store_true", help="plan only; write and touch nothing", default=d)
    parser.add_argument("--home", metavar="DIR", help="target home directory (default: $HOME)", default=d)
    parser.add_argument("--config", dest="config_path", metavar="FILE", help="config.json path (default: <home>/.config/ephemeros-dots/config.json)", default=d)
    parser.add_argument("--state-dir", metavar="DIR", help="deploy journal + backups (default: <home>/.local/state/ephemeros-dots)", default=d)
    parser.add_argument("--no-reload", action="store_true", help="skip live compositor/shell reload", default=d)
    parser.add_argument(
        "--compositor",
        choices=COMPOSITOR_CHOICES,
        help="which compositor packages to deploy (default: auto = both)",
        default=argparse.SUPPRESS if suppress else "auto",
    )
    parser.add_argument("--palette", metavar="ID", help="override look.palette for this run", default=d)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ephemeros-dotsctl",
        description="Render, deploy and live-reload the Ephemeros dual-compositor rice (Hyprland + Niri).",
    )
    parser.add_argument(
        "--version", action="version", version=f"ephemeros-dots {__version__}"
    )
    _add_common_flags(parser)

    sub = parser.add_subparsers(dest="command", required=True)

    def _mk(name: str, help: str) -> argparse.ArgumentParser:
        # Accept the shared flags after the subcommand too; SUPPRESS keeps
        # any value parsed before the subcommand intact.
        child = sub.add_parser(name, help=help)
        _add_common_flags(child, suppress=True)
        return child

    _mk("apply", "render + deploy (+ reload) the full rice")
    _mk("status", "show active palette, config path and managed links")
    _mk("reload", "best-effort live reload of compositor + shell")

    p_palette = _mk("palette", "list or switch palettes")
    palette_sub = p_palette.add_subparsers(dest="palette_cmd", required=True)
    p_palette_list = palette_sub.add_parser("list", help="show available palettes")
    _add_common_flags(p_palette_list, suppress=True)
    p_palette_set = palette_sub.add_parser("set", help="switch look.palette and re-apply")
    _add_common_flags(p_palette_set, suppress=True)
    p_palette_set.add_argument("id", metavar="ID")

    p_set = _mk("set", "set look.<key> or commands.<key> and re-apply")
    p_set.add_argument("key", metavar="section.key", help="e.g. look.radius or commands.terminal")
    p_set.add_argument("value", metavar="VALUE")

    p_bind = _mk("bind", "view or update keybinds")
    bind_sub = p_bind.add_subparsers(dest="bind_cmd", required=True)
    p_bind_list = bind_sub.add_parser("list", help="table of all keybinds")
    _add_common_flags(p_bind_list, suppress=True)
    p_bind_set = bind_sub.add_parser("set", help="update one keybind and re-apply")
    _add_common_flags(p_bind_set, suppress=True)
    p_bind_set.add_argument("id", metavar="ID")
    p_bind_set.add_argument("mod", metavar="MOD")
    p_bind_set.add_argument("key", metavar="KEY")
    p_bind_set.add_argument("command_key", metavar="COMMAND_KEY")

    p_reset = _mk("reset", "undo the managed deploy (restore backups)")
    p_reset.add_argument(
        "--no-restore", action="store_true", help="remove managed files without restoring backups"
    )
    return parser


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------

def _command_label(args: argparse.Namespace) -> str:
    if args.command == "palette":
        return f"palette {args.palette_cmd}"
    if args.command == "bind":
        return f"bind {args.bind_cmd}"
    return args.command


def _ok(args: argparse.Namespace, cmd: str, data: dict) -> int:
    if args.json:
        print(
            json.dumps(
                {"ok": True, "command": cmd, "data": data, "code": CODE_OK},
                ensure_ascii=False,
            )
        )
    return 0


def _err(args: argparse.Namespace, cmd: str, error: str, code: str) -> int:
    if args.json:
        print(
            json.dumps(
                {"ok": False, "command": cmd, "error": error, "code": code},
                ensure_ascii=False,
            )
        )
    else:
        print(f"error: {error}", file=sys.stderr)
    return 1


def _reload_line(reloads: dict) -> str:
    if not reloads:
        return "skipped (--no-reload)"
    return " ".join(f"{name}={state}" for name, state in sorted(reloads.items()))


# ---------------------------------------------------------------------------
# Subcommand implementations
# ---------------------------------------------------------------------------

def _cmd_apply(args, home: Path, config_path: Path, state_dir: Path) -> int:
    config = load_config(config_path, create=not args.dry_run)
    if args.palette:
        config["look"]["palette"] = parse_value("look.palette", args.palette)
        if not args.dry_run:
            save_config(config, config_path)
    summary = run_apply(
        config,
        home=home,
        state_dir=state_dir,
        compositor=args.compositor,
        dry_run=args.dry_run,
        do_reload=not args.no_reload and not args.dry_run,
    )
    if args.json:
        return _ok(args, "apply", summary)
    pal = PALETTES[summary["palette"]]
    print(f"palette   : {pal.label} ({pal.id})")
    print(f"render dir: {summary['render_dir']}")
    deploy = summary["deploy"]
    if args.dry_run:
        print(f"plan      : would render + deploy {deploy['files']} file(s)")
        for rel in deploy["deployed"]:
            print(f"  would deploy: {rel}")
    else:
        print(f"rendered  : {summary['rendered']} file(s)")
        print(
            f"deployed  : {len(deploy['deployed'])} file(s) "
            f"({len(deploy['skipped'])} already up to date, "
            f"{len(deploy['backed_up'])} foreign backed up)"
        )
        print(f"reload    : {_reload_line(summary['reload'])}")
    return 0


def _cmd_status(args, home: Path, config_path: Path, state_dir: Path) -> int:
    exists = config_path.exists()
    config = load_config(config_path, create=False)
    pal = renderers.effective_palette(config)
    deploy = stow.status(state_dir)
    detected = live_reload.detect()
    data = {
        "version": __version__,
        "config_path": str(config_path),
        "config_exists": exists,
        "palette": {
            "id": pal.id,
            "label": pal.label,
            "is_light": pal.is_light,
            "bg": pal.bg,
            "fg": pal.fg,
            "accent": pal.accent,
            "accent2": pal.accent2,
        },
        "compositor": {"selected": args.compositor, "detected": detected},
        "render_dir": str(renderers.rendered_tree(home)),
        "state_dir": str(state_dir),
        "deploy": deploy,
        "wallpaper": live_reload.wallpaper_target(config, home),
    }
    if args.json:
        return _ok(args, "status", data)
    print(f"config     : {config_path}" + ("" if exists else "  (defaults; run `apply` to create)"))
    print(f"palette    : {pal.label} ({pal.id}, {'light' if pal.is_light else 'dark'})")
    active = [name for name, on in detected.items() if on] or ["none"]
    print(f"compositor : {args.compositor} (detected: {', '.join(active)})")
    print(f"render dir : {data['render_dir']}")
    print(f"managed    : {deploy['managed_files']} file(s) ({deploy['backed_up_files']} backed up)")
    print(f"last deploy: {deploy['last_deploy'] or 'never'}")
    print(f"wallpaper  : {data['wallpaper']}")
    return 0


def _cmd_palette_list(args, config_path: Path) -> int:
    config = load_config(config_path, create=False)
    active = config["look"]["palette"]
    data = {
        "active": active,
        "palettes": [
            {
                "id": pal.id,
                "label": pal.label,
                "bg": pal.bg,
                "fg": pal.fg,
                "accent": pal.accent,
                "accent2": pal.accent2,
                "is_light": pal.is_light,
                "active": pal.id == active,
            }
            for pal in PALETTES.values()
        ],
    }
    if args.json:
        return _ok(args, "palette list", data)
    for pal in PALETTES.values():
        mark = "->" if pal.id == active else "  "
        print(f"{mark} {pal.id:<16} {pal.label:<18} bg {pal.bg}  accent {pal.accent}")
    return 0


def _cmd_palette_set(args, home: Path, config_path: Path, state_dir: Path) -> int:
    config = load_config(config_path, create=True)
    value = parse_value("look.palette", args.id)
    config["look"]["palette"] = value
    save_config(config, config_path)
    summary = run_apply(
        config,
        home=home,
        state_dir=state_dir,
        compositor=args.compositor,
        dry_run=args.dry_run,
        do_reload=not args.no_reload and not args.dry_run,
    )
    data = {"palette": value, "apply": summary}
    if args.json:
        return _ok(args, "palette set", data)
    pal = PALETTES[value]
    print(f"palette -> {pal.label} ({pal.id})")
    print(f"deployed : {len(summary['deploy']['deployed'])} file(s)")
    print(f"reload   : {_reload_line(summary['reload'])}")
    return 0


def _cmd_set(args, home: Path, config_path: Path, state_dir: Path) -> int:
    config = load_config(config_path, create=True)
    value = set_config_value(config, args.key, args.value)
    save_config(config, config_path)
    summary = run_apply(
        config,
        home=home,
        state_dir=state_dir,
        compositor=args.compositor,
        dry_run=args.dry_run,
        do_reload=not args.no_reload and not args.dry_run,
    )
    data = {"key": args.key, "value": value, "apply": summary}
    if args.json:
        return _ok(args, "set", data)
    print(f"{args.key} = {value!r}")
    print(f"deployed : {len(summary['deploy']['deployed'])} file(s)")
    print(f"reload   : {_reload_line(summary['reload'])}")
    return 0


def _cmd_bind_list(args, config_path: Path) -> int:
    config = load_config(config_path, create=False)
    binds = config["keybinds"]
    data = {"binds": binds}
    if args.json:
        return _ok(args, "bind list", data)
    header = ("id", "mod", "key", "command_key", "label")
    rows = [
        (b["id"], b["mod"], b["key"], b["command_key"], b["label"]) for b in binds
    ]
    widths = [
        max(len(header[i]), *(len(r[i]) for r in rows)) for i in range(5)
    ]
    fmt = "  ".join(f"{{:<{w}}}" for w in widths)
    print(fmt.format(*header))
    for row in rows:
        print(fmt.format(*row))
    return 0


def _cmd_bind_set(args, home: Path, config_path: Path, state_dir: Path) -> int:
    config = load_config(config_path, create=True)
    bind = set_bind_value(config, args.id, args.mod, args.key, args.command_key)
    save_config(config, config_path)
    summary = run_apply(
        config,
        home=home,
        state_dir=state_dir,
        compositor=args.compositor,
        dry_run=args.dry_run,
        do_reload=not args.no_reload and not args.dry_run,
    )
    data = {"bind": bind, "apply": summary}
    if args.json:
        return _ok(args, "bind set", data)
    print(f"{bind['id']}: {bind['mod']}+{bind['key']} -> {bind['command_key']}")
    print(f"deployed : {len(summary['deploy']['deployed'])} file(s)")
    print(f"reload   : {_reload_line(summary['reload'])}")
    return 0


def _cmd_reset(args, home: Path, state_dir: Path) -> int:
    if args.no_restore:
        if args.dry_run:
            journal = stow.load_journal(state_dir)
            result = {
                "restored": [],
                "removed": sorted(journal["deployed"]),
                "pruned_dirs": [],
            }
        else:
            journal = stow.load_journal(state_dir)
            for info in journal["deployed"].values():
                info["backup"] = None
            stow.save_journal(state_dir, journal)
            result = stow.reset(home, state_dir)
    else:
        result = stow.reset(home, state_dir, dry_run=args.dry_run)
    if args.json:
        return _ok(args, "reset", result)
    print(f"removed   : {len(result['removed'])} managed file(s)")
    print(f"restored  : {len(result['restored'])} backup(s)")
    print(f"pruned    : {len(result['pruned_dirs'])} empty dir(s)")
    return 0


def _cmd_reload(args, home: Path, config_path: Path) -> int:
    config = load_config(config_path, create=False)
    statuses = live_reload.reload_all(
        config, env=None, dry_run=args.dry_run, home=home
    )
    data = {"reload": statuses}
    if args.json:
        return _ok(args, "reload", data)
    for name, state in sorted(statuses.items()):
        print(f"{name:<10}: {state}")
    return 0


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _dispatch(args, home: Path, config_path: Path, state_dir: Path) -> int:
    if args.command == "apply":
        return _cmd_apply(args, home, config_path, state_dir)
    if args.command == "status":
        return _cmd_status(args, home, config_path, state_dir)
    if args.command == "reload":
        return _cmd_reload(args, home, config_path)
    if args.command == "palette":
        if args.palette_cmd == "list":
            return _cmd_palette_list(args, config_path)
        return _cmd_palette_set(args, home, config_path, state_dir)
    if args.command == "set":
        return _cmd_set(args, home, config_path, state_dir)
    if args.command == "bind":
        if args.bind_cmd == "list":
            return _cmd_bind_list(args, config_path)
        return _cmd_bind_set(args, home, config_path, state_dir)
    if args.command == "reset":
        return _cmd_reset(args, home, state_dir)
    raise ValueError(f"unknown command {args.command!r}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    home = Path(args.home).expanduser() if args.home else Path.home()
    if args.config_path:
        config_path = Path(args.config_path).expanduser()
    else:
        config_path = config_path_for(home)
    if args.state_dir:
        state_dir = Path(args.state_dir).expanduser()
    else:
        state_dir = home / ".local" / "state" / "ephemeros-dots"

    cmd = _command_label(args)
    try:
        return _dispatch(args, home, config_path, state_dir)
    except DotsValidationError as exc:
        return _err(args, cmd, str(exc), CODE_VALIDATION)
    except (OSError, RuntimeError, ValueError) as exc:
        return _err(args, cmd, str(exc), CODE_ERROR)


if __name__ == "__main__":
    raise SystemExit(main())
