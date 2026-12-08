"""Stow deploy/backup/reset round-trip + ephemeros-dotsctl CLI tests."""

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ephemeros_dots import renderers, stow
from ephemeros_dots.cli import main as cli_main


def run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = cli_main(list(argv))
    return rc, buf.getvalue()


def envelope(text: str) -> dict:
    lines = [line for line in text.strip().splitlines() if line.strip()]
    assert len(lines) == 1, f"expected a single-line JSON envelope, got {lines}"
    return json.loads(lines[0])


class StowRoundTripTests(unittest.TestCase):
    """apply -> (re-apply idempotent) -> backup of foreign file -> reset."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="dots-stow-"))
        self.home = self.base / "home"
        self.source = self.base / "rendered"
        self.state = self.base / "state"
        self.home.mkdir()
        self.state.mkdir()
        # tiny fabricated rendered tree: one compositor + one shared file
        for rel in (
            "hypr/.config/hypr/hyprland.conf",
            "waybar/.config/waybar/style.css",
        ):
            target = self.source / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"# {rel}\n")
        # a foreign file that must be backed up, not destroyed
        foreign = self.home / ".config" / "hypr" / "hyprland.conf"
        foreign.parent.mkdir(parents=True)
        foreign.write_text("FOREIGN CONFIG\n")

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def test_deploy_backs_up_foreign_and_reset_restores(self):
        result = stow.deploy(self.source, self.home, self.state)
        self.assertEqual(result["files"], 2)
        self.assertIn(".config/hypr/hyprland.conf", result["backed_up"])
        self.assertEqual(len(result["deployed"]), 2)

        deployed = self.home / ".config" / "hypr" / "hyprland.conf"
        self.assertTrue(deployed.is_symlink())
        self.assertIn("hyprland.conf", deployed.read_text())
        self.assertNotIn("FOREIGN", deployed.read_text())
        backups = list((self.state / "backups").iterdir())
        self.assertEqual(len(backups), 1)

        # second deploy is a no-op (links already point at the source)
        again = stow.deploy(self.source, self.home, self.state)
        self.assertEqual(again["deployed"], [])
        self.assertEqual(len(again["skipped"]), 2)

        # reset restores the pre-Ephemeros state exactly
        reset = stow.reset(self.home, self.state)
        self.assertEqual(reset["restored"], [".config/hypr/hyprland.conf"])
        self.assertEqual(reset["removed"], [".config/waybar/style.css"])
        self.assertEqual(deployed.read_text(), "FOREIGN CONFIG\n")
        self.assertFalse(deployed.is_symlink())
        self.assertFalse((self.home / ".config" / "waybar").exists())
        self.assertEqual(stow.status(self.state)["managed_files"], 0)

    def test_deploy_copy_mode_and_journal(self):
        result = stow.deploy(self.source, self.home, self.state, mode="copy")
        self.assertEqual(result["mode"], "copy")
        deployed = self.home / ".config" / "hypr" / "hyprland.conf"
        self.assertFalse(deployed.is_symlink())
        journal = stow.load_journal(self.state)
        self.assertEqual(
            journal["deployed"][".config/hypr/hyprland.conf"]["mode"], "copy"
        )
        stow.reset(self.home, self.state)
        self.assertEqual(deployed.read_text(), "FOREIGN CONFIG\n")

    def test_compositor_filter_packages(self):
        self.assertIsNone(stow.compositor_packages("auto"))
        self.assertIsNone(stow.compositor_packages("both"))
        self.assertEqual(stow.compositor_packages("hyprland"), {"hypr"})
        self.assertEqual(stow.compositor_packages("niri"), {"niri"})


class CliTests(unittest.TestCase):
    """Full CLI surface against an isolated fake home + state dir."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="dots-cli-"))
        self.home = self.base / "home"
        self.state = self.base / "state"
        self.config_path = self.home / ".config" / "ephemeros-dots" / "config.json"
        self.common = [
            "--json",
            "--home",
            str(self.home),
            "--config",
            str(self.config_path),
            "--state-dir",
            str(self.state),
        ]
        # shrink the offline wallpaper render for test speed
        self._orig_wp_size = renderers.WALLPAPER_SIZE
        renderers.WALLPAPER_SIZE = (48, 32)

    def tearDown(self):
        renderers.WALLPAPER_SIZE = self._orig_wp_size
        shutil.rmtree(self.base, ignore_errors=True)

    def apply(self, *extra: str) -> dict:
        rc, out = run_cli(self.common + ["apply", "--no-reload", *extra])
        data = envelope(out)
        self.assertEqual(rc, 0, data)
        self.assertTrue(data["ok"])
        return data["data"]

    def test_apply_renders_and_deploys_all_files(self):
        summary = self.apply()
        self.assertEqual(summary["palette"], "nordic-frost")
        self.assertEqual(summary["rendered"], 14)
        self.assertEqual(len(summary["deploy"]["deployed"]), 14)
        for rel in (
            ".config/hypr/hyprland.lua",
            ".config/hypr/hyprland.conf",
            ".config/niri/config.kdl",
            ".config/waybar/config.jsonc",
            ".config/waybar/style.css",
            ".config/fuzzel/fuzzel.ini",
            ".config/swaync/config.json",
            ".config/swaync/style.css",
            ".config/kitty/kitty.conf",
            ".config/wlogout/layout",
            ".config/wlogout/style.css",
            ".config/gtk-3.0/settings.ini",
            ".config/gtk-4.0/gtk.css",
            ".config/ephemeros-dots/wallpaper.png",
        ):
            deployed = self.home / rel
            self.assertTrue(deployed.is_symlink(), rel)
        # re-apply: everything already points at the rendered tree
        second = self.apply()
        self.assertEqual(len(second["deploy"]["skipped"]), 14)
        self.assertEqual(second["deploy"]["deployed"], [])

    def test_apply_compositor_filter_niri(self):
        summary = self.apply("--compositor", "niri")
        deployed = summary["deploy"]["deployed"]
        self.assertFalse(any("hyprland" in rel for rel in deployed))
        self.assertTrue(any("niri/config.kdl" in rel for rel in deployed))
        self.assertFalse((self.home / ".config/hypr/hyprland.lua").exists())
        self.assertTrue((self.home / ".config/niri/config.kdl").is_symlink())

    def test_apply_palette_flag_overrides_and_persists(self):
        summary = self.apply("--palette", "midnight-indigo")
        self.assertEqual(summary["palette"], "midnight-indigo")
        saved = json.loads(self.config_path.read_text())
        self.assertEqual(saved["look"]["palette"], "midnight-indigo")
        kdl = (self.home / ".config/niri/config.kdl").read_text()
        self.assertIn("#7c74ffff", kdl)

    def test_apply_dry_run_touches_nothing(self):
        rc, out = run_cli(self.common + ["--dry-run", "apply", "--no-reload"])
        data = envelope(out)
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["data"]["plan"]), 14)
        self.assertFalse(self.config_path.exists())
        self.assertFalse(renderers.rendered_tree(self.home).exists())
        self.assertEqual(stow.status(self.state)["managed_files"], 0)

    def test_status_envelope(self):
        self.apply()
        rc, out = run_cli(self.common + ["status"])
        data = envelope(out)
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])
        payload = data["data"]
        self.assertEqual(payload["palette"]["id"], "nordic-frost")
        self.assertTrue(payload["config_exists"])
        self.assertEqual(payload["deploy"]["managed_files"], 14)
        self.assertEqual(payload["compositor"]["selected"], "auto")

    def test_palette_list_and_set(self):
        rc, out = run_cli(self.common + ["palette", "list"])
        data = envelope(out)
        self.assertEqual(rc, 0)
        self.assertEqual(len(data["data"]["palettes"]), 4)
        self.assertEqual(data["data"]["active"], "nordic-frost")
        self.assertFalse(self.config_path.exists())  # list must not create

        rc, out = run_cli(
            self.common + ["palette", "set", "terracotta-warm", "--no-reload"]
        )
        data = envelope(out)
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["palette"], "terracotta-warm")
        lua = (self.home / ".config/hypr/hyprland.lua").read_text()
        self.assertIn("rgba(e06d44ff)", lua)

    def test_set_propagates_to_both_compositors(self):
        self.apply()
        rc, out = run_cli(self.common + ["set", "look.radius", "16", "--no-reload"])
        data = envelope(out)
        self.assertEqual(rc, 0)
        self.assertEqual(data["data"]["value"], 16)

        saved = json.loads(self.config_path.read_text())
        self.assertEqual(saved["look"]["radius"], 16)
        lua = (self.home / ".config/hypr/hyprland.lua").read_text()
        kdl = (self.home / ".config/niri/config.kdl").read_text()
        self.assertIn("rounding         = 16", lua)
        self.assertIn("corner-radius 16", kdl)

        rc, out = run_cli(self.common + ["set", "commands.terminal", "foot", "--no-reload"])
        self.assertEqual(rc, 0)
        lua = (self.home / ".config/hypr/hyprland.lua").read_text()
        kdl = (self.home / ".config/niri/config.kdl").read_text()
        conf = (self.home / ".config/hypr/hyprland.conf").read_text()
        self.assertIn('hl.dsp.exec_cmd("foot")', lua)
        self.assertIn("bind = SUPER, Return, exec, foot", conf)
        self.assertIn('spawn "foot";', kdl)

    def test_bind_list_and_set(self):
        self.apply()
        rc, out = run_cli(self.common + ["bind", "list"])
        data = envelope(out)
        self.assertEqual(rc, 0)
        self.assertEqual(len(data["data"]["binds"]), 30)

        rc, out = run_cli(
            self.common
            + ["bind", "set", "launcher", "Super+Ctrl", "P", "launcher", "--no-reload"]
        )
        data = envelope(out)
        self.assertEqual(rc, 0)
        bind = data["data"]["bind"]
        self.assertEqual(bind["mod"], "Super+Ctrl")

        lua = (self.home / ".config/hypr/hyprland.lua").read_text()
        kdl = (self.home / ".config/niri/config.kdl").read_text()
        conf = (self.home / ".config/hypr/hyprland.conf").read_text()
        self.assertIn("SUPER + CTRL + P", lua)
        self.assertIn("bind = SUPER CTRL, P, exec, fuzzel", conf)
        self.assertIn("Mod+Ctrl+P { spawn", kdl)

    def test_reset_no_restore_removes_managed_links(self):
        self.apply()
        rc, out = run_cli(self.common + ["reset", "--no-restore"])
        data = envelope(out)
        self.assertEqual(rc, 0)
        self.assertEqual(len(data["data"]["removed"]), 14)
        self.assertFalse((self.home / ".config/hypr/hyprland.lua").exists())
        self.assertEqual(stow.status(self.state)["managed_files"], 0)

    def test_reset_dry_run_keeps_links(self):
        self.apply()
        rc, out = run_cli(self.common + ["--dry-run", "reset"])
        data = envelope(out)
        self.assertEqual(rc, 0)
        self.assertEqual(len(data["data"]["removed"]), 14)
        self.assertTrue((self.home / ".config/hypr/hyprland.lua").is_symlink())
        self.assertEqual(stow.status(self.state)["managed_files"], 14)

    def test_reload_dry_run_envelope(self):
        rc, out = run_cli(self.common + ["reload", "--dry-run"])
        data = envelope(out)
        self.assertEqual(rc, 0)
        self.assertIn("hyprland", data["data"]["reload"])
        self.assertIn("waybar", data["data"]["reload"])

    def test_validation_errors_use_json_envelope(self):
        cases = [
            (["set", "look.radius", "999"], "look.radius", "set"),
            (["set", "look.opacity", "0.2"], "look.opacity", "set"),
            (["set", "commands.bogus", "x"], "commands.bogus", "set"),
            (
                ["palette", "set", "not-a-palette", "--no-reload"],
                "look.palette",
                "palette set",
            ),
            (["bind", "set", "nope", "Super", "X", "terminal"], "keybinds", "bind set"),
        ]
        for argv, field, command in cases:
            rc, out = run_cli(self.common + argv)
            data = envelope(out)
            self.assertEqual(rc, 1, argv)
            self.assertFalse(data["ok"], argv)
            self.assertEqual(data["code"], "validation", argv)
            self.assertIn(field, data["error"], argv)
            self.assertEqual(data["command"], command, argv)

    def test_unknown_bind_bad_command_key(self):
        rc, out = run_cli(
            self.common
            + ["bind", "set", "terminal", "Super", "X", "no-such-command", "--no-reload"]
        )
        data = envelope(out)
        self.assertEqual(rc, 1)
        self.assertEqual(data["code"], "validation")


if __name__ == "__main__":
    unittest.main()
