"""Atomic deployer: symlink/copy rendered dotfiles with a backup journal.

Rendered trees look like ``<pkg>/.config/<rest>`` (stow-style packages);
deploying maps ``<pkg>/<rest>`` to ``~/<rest>``.  Foreign files are backed
up first and everything is recorded in ``<state_dir>/state.json``, so
``ephemeros-dotsctl reset`` restores the pre-Ephemeros state exactly.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

JOURNAL_VERSION = 1
MODES = ("symlink", "copy")
COMPOSITOR_PACKAGES = {"hypr", "niri"}


def journal_path(state_dir: str | Path) -> Path:
    return Path(state_dir).expanduser() / "state.json"


def empty_journal() -> dict:
    return {
        "version": JOURNAL_VERSION,
        "deployed": {},
        "created_dirs": [],
        "last_deploy": None,
    }


def load_journal(state_dir: str | Path) -> dict:
    p = journal_path(state_dir)
    if not p.exists():
        return empty_journal()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty_journal()
    if not isinstance(data, dict) or not isinstance(data.get("deployed"), dict):
        return empty_journal()
    data.setdefault("version", JOURNAL_VERSION)
    data.setdefault("created_dirs", [])
    data.setdefault("last_deploy", None)
    return data


def save_journal(state_dir: str | Path, journal: dict) -> None:
    p = journal_path(state_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".state-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(journal, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, p)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def compositor_packages(choice: str) -> set[str] | None:
    """Map ``--compositor auto|both|hyprland|niri`` to filtered packages.

    ``None`` means "deploy everything"; otherwise only the chosen
    compositor package is deployed (shared packages always deploy).
    """
    if choice == "hyprland":
        return {"hypr"}
    if choice == "niri":
        return {"niri"}
    return None  # auto / both


def _filtered(rels: list[str], packages: set[str] | None) -> list[str]:
    if packages is None:
        return rels
    return [
        rel
        for rel in rels
        if rel.split("/", 1)[0] not in COMPOSITOR_PACKAGES
        or rel.split("/", 1)[0] in packages
    ]


def _list_rels(
    source: Path,
    packages: set[str] | None,
    rels: list[str] | None,
) -> list[str]:
    if rels is not None:
        return _filtered([str(r) for r in rels], packages)
    found = [
        p.relative_to(source).as_posix()
        for p in sorted(source.rglob("*"))
        if p.is_file()
    ]
    return _filtered(found, packages)


def _ensure_parent(target: Path, home: Path) -> list[str]:
    """Create missing parent dirs; return the dirs created (home-relative)."""
    created: list[str] = []
    chain: list[Path] = []
    p = target.parent
    while not p.exists():
        chain.append(p)
        parent = p.parent
        if parent == p:
            break
        p = parent
    for d in reversed(chain):
        d.mkdir()
        try:
            created.append(d.relative_to(home).as_posix())
        except ValueError:
            pass
    return created


def deploy(
    source_root: str | Path,
    home: str | Path,
    state_dir: str | Path,
    *,
    rels: list[str] | None = None,
    packages: set[str] | None = None,
    mode: str = "symlink",
    dry_run: bool = False,
) -> dict:
    """Deploy rendered files from *source_root* into *home*.

    Symlinks (default) point at the rendered tree so later re-renders are
    live instantly; ``mode="copy"`` writes real files.  Pre-existing
    foreign targets are backed up under ``<state_dir>/backups/``.
    """
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    source = Path(source_root).expanduser().resolve()
    home_p = Path(home).expanduser().resolve()
    journal = load_journal(state_dir)
    backups_dir = Path(state_dir).expanduser() / "backups"

    all_rels = _list_rels(source, packages, rels)
    result = {
        "mode": mode,
        "files": len(all_rels),
        "deployed": [],
        "backed_up": [],
        "skipped": [],
    }
    seq = len(journal["deployed"])
    for rel in all_rels:
        target_rel = rel.split("/", 1)[1]
        source_file = source / rel
        target = home_p / target_rel
        entry = journal["deployed"].get(target_rel)

        if (
            mode == "symlink"
            and target.is_symlink()
            and os.path.realpath(target) == str(source_file)
        ):
            result["skipped"].append(target_rel)
            continue

        exists = target.exists() or target.is_symlink()
        backup_rel = entry.get("backup") if entry is not None else None
        backed_up = False
        if exists and entry is None:
            # Foreign target: snapshot before replacing.
            seq += 1
            backed_up = True
            if not dry_run:
                backups_dir.mkdir(parents=True, exist_ok=True)
                name = f"{seq:04d}_{target.name}"
                shutil.copy2(target, backups_dir / name, follow_symlinks=True)
                backup_rel = f"backups/{name}"

        if dry_run:
            if backed_up:
                result["backed_up"].append(target_rel)
            result["deployed"].append(target_rel)
            continue

        created = _ensure_parent(target, home_p)
        journal["created_dirs"].extend(created)

        if exists:
            if target.is_dir() and not target.is_symlink():
                raise RuntimeError(
                    f"refusing to replace directory {target} with a file"
                )
            if target.is_symlink():
                target.unlink()
            else:
                os.remove(target)

        if mode == "symlink":
            tmp = target.with_name(target.name + ".ephemeros-new")
            if tmp.is_symlink() or tmp.exists():
                tmp.unlink()
            os.symlink(str(source_file), tmp)
            os.replace(tmp, target)
        else:
            data = source_file.read_bytes()
            fd, tmp = tempfile.mkstemp(
                dir=str(target.parent), prefix=target.name + ".eph-"
            )
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                os.replace(tmp, target)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise

        journal["deployed"][target_rel] = {
            "source": str(source_file),
            "backup": backup_rel,
            "mode": mode,
        }
        if backed_up:
            result["backed_up"].append(target_rel)
        result["deployed"].append(target_rel)

    if not dry_run:
        journal["created_dirs"] = sorted(set(journal["created_dirs"]))
        journal["last_deploy"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        save_journal(state_dir, journal)
    return result


def reset(
    home: str | Path,
    state_dir: str | Path,
    *,
    dry_run: bool = False,
) -> dict:
    """Undo a deploy: restore backups, remove managed files, prune dirs."""
    journal = load_journal(state_dir)
    home_p = Path(home).expanduser().resolve()
    restored: list[str] = []
    removed: list[str] = []

    for target_rel, info in sorted(journal["deployed"].items(), reverse=True):
        target = home_p / target_rel
        if dry_run:
            (restored if info.get("backup") else removed).append(target_rel)
            continue
        if target.is_dir() and not target.is_symlink():
            continue
        if target.is_symlink() or target.exists():
            if target.is_symlink():
                target.unlink()
            else:
                os.remove(target)
        backup = info.get("backup")
        if backup:
            bpath = Path(state_dir).expanduser() / backup
            if bpath.exists():
                _ensure_parent(target, home_p)
                shutil.copy2(bpath, target)
                restored.append(target_rel)
            else:
                removed.append(target_rel)
        else:
            removed.append(target_rel)

    pruned: list[str] = []
    if not dry_run:
        dirs = sorted(
            set(journal.get("created_dirs", [])),
            key=lambda r: r.count("/"),
            reverse=True,
        )
        for drel in dirs:
            dpath = home_p / drel
            try:
                if dpath.is_dir() and not any(dpath.iterdir()):
                    dpath.rmdir()
                    pruned.append(drel)
            except OSError:
                pass
        save_journal(state_dir, empty_journal())
    return {
        "restored": restored,
        "removed": removed,
        "pruned_dirs": pruned,
    }


def status(state_dir: str | Path) -> dict:
    journal = load_journal(state_dir)
    return {
        "managed_files": len(journal["deployed"]),
        "backed_up_files": sum(
            1 for e in journal["deployed"].values() if e.get("backup")
        ),
        "last_deploy": journal.get("last_deploy"),
    }
