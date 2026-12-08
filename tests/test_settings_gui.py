"""Settings GUI tests — PySide6 window under QT_QPA_PLATFORM=offscreen."""

import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
except ImportError:  # pragma: no cover - GUI extras not installed
    QApplication = None

if QApplication is not None:
    from ephemeros_dots.palettes import EDITORIAL_LIGHT, NORDIC_FROST, PALETTES
    from ephemeros_dots.schema import (
        DotsValidationError,
        default_config,
        load_config,
    )
    from ephemeros_dots.settings_gui import SettingsWindow


@unittest.skipUnless(QApplication is not None, "PySide6 not installed")
class SettingsGuiTests(unittest.TestCase):
    WALLPAPER_SIZE = (48, 32)

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="dots-gui-"))
        self.home = self.base / "home"
        self.state = self.base / "state"
        self.config_path = self.home / ".config" / "ephemeros-dots" / "config.json"
        self.config = default_config()
        self.window = SettingsWindow(
            self.config,
            config_path=self.config_path,
            home=self.home,
            state_dir=self.state,
        )
        self.window.show()
        # shrink the offline wallpaper render for test speed
        from ephemeros_dots import renderers

        self._renderers = renderers
        self._orig_wp_size = renderers.WALLPAPER_SIZE
        renderers.WALLPAPER_SIZE = self.WALLPAPER_SIZE

    def tearDown(self):
        self.window.close()
        # Deterministically destroy the parentless top-level. deleteLater()
        # is loop-guarded (no event loop in tests), so stale windows would
        # pile up and make every app-wide setStyleSheet slower (quadratic).
        try:
            import shiboken6

            shiboken6.delete(self.window)
        except ImportError:  # pragma: no cover
            self.window.deleteLater()
            QApplication.processEvents()
        self._renderers.WALLPAPER_SIZE = self._orig_wp_size
        shutil.rmtree(self.base, ignore_errors=True)

    def apply(self, **kwargs):
        return self.window.apply_settings(**kwargs)

    def test_window_structure(self):
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertEqual(self.window.tabs.tabText(0), "Look")
        self.assertEqual(self.window.tabs.tabText(1), "Commands && Keybinds")
        self.assertEqual(
            sorted(self.window.cards), sorted(PALETTES)
        )
        self.assertEqual(len(self.window.command_edits), 10)
        self.assertEqual(self.window.bind_table.rowCount(), 30)
        self.assertEqual(self.window.bind_table.columnCount(), 5)

    def test_active_palette_card_marked(self):
        active = [pid for pid, card in self.window.cards.items() if card.property("active")]
        self.assertEqual(active, [self.window.active_id])
        self.assertEqual(self.window.active_id, "nordic-frost")

    def test_qss_adapts_to_every_palette_including_light(self):
        for pid, pal in PALETTES.items():
            self.window._select_palette(pid)
            self.assertIn(pal.bg.lstrip("#"), self.window.last_qss)
            self.assertIn(pal.accent.lstrip("#"), self.window.last_qss)
        # back to the light palette for an explicit assertion
        self.window._select_palette("editorial-light")
        self.assertIn(EDITORIAL_LIGHT.bg.lstrip("#"), self.window.last_qss)
        self.assertEqual(self.window.active_id, "editorial-light")

    def test_collect_config_defaults_round_trip(self):
        collected = self.window.collect_config()
        self.assertEqual(collected["look"]["palette"], "nordic-frost")
        self.assertEqual(collected["look"]["radius"], 12)
        self.assertEqual(collected["look"]["opacity"], 0.92)
        self.assertEqual(collected["commands"]["terminal"], "kitty")
        self.assertEqual(collected["keybinds"][0]["mod"], "Super")

    def test_apply_flow_saves_renders_and_deploys(self):
        self.window._select_palette("terracotta-warm")
        self.window.radius_spin.setValue(18)
        self.window.command_edits["terminal"].setText("foot")
        key_item = self.window.bind_table.item(0, 3)
        key_item.setText("T")

        summary = self.apply(live_reload=False)
        self.assertEqual(summary["palette"], "terracotta-warm")
        self.assertEqual(summary["deploy"]["files"], 14)

        saved = json.loads(self.config_path.read_text())
        self.assertEqual(saved["look"]["palette"], "terracotta-warm")
        self.assertEqual(saved["look"]["radius"], 18)
        self.assertEqual(saved["commands"]["terminal"], "foot")
        self.assertEqual(saved["keybinds"][0]["key"], "T")

        lua = (self.home / ".config/hypr/hyprland.lua").read_text()
        kdl = (self.home / ".config/niri/config.kdl").read_text()
        self.assertTrue((self.home / ".config/hypr/hyprland.lua").is_symlink())
        self.assertIn("rounding         = 18", lua)
        self.assertIn('hl.dsp.exec_cmd("foot")', lua)
        self.assertIn("SUPER + T", lua)
        self.assertIn("corner-radius 18", kdl)
        self.assertIn('spawn "foot";', kdl)

        # window state follows the applied config
        self.assertEqual(self.window.active_id, "terracotta-warm")
        reload_saved = load_config(self.config_path)
        self.assertEqual(reload_saved["look"]["palette"], "terracotta-warm")

    def test_accent_override_previews_in_qss(self):
        self.window.accent_edit.setText("#ff0000")
        self.window.apply_theme()
        self.assertIn("ff0000", self.window.last_qss)

    def test_invalid_input_raises_validation_error(self):
        self.window.font_edit.setText("")
        with self.assertRaises(DotsValidationError):
            self.window.apply_settings(live_reload=False)

    def test_reset_defaults_restores_widgets(self):
        self.window.radius_spin.setValue(24)
        self.window.gaps_out_spin.setValue(32)
        self.window._select_palette("midnight-indigo")
        self.window._reset_defaults()
        self.assertEqual(self.window.radius_spin.value(), 12)
        self.assertEqual(self.window.gaps_out_spin.value(), 10)
        self.assertEqual(self.window.active_id, "nordic-frost")
        self.assertEqual(self.window.command_edits["terminal"].text(), "kitty")


if __name__ == "__main__":
    unittest.main()
