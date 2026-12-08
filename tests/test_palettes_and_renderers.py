"""Palette math + renderer output tests (structure, validity, propagation)."""

import configparser
import json
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ephemeros_dots import renderers
from ephemeros_dots.palettes import (
    EDITORIAL_LIGHT,
    NORDIC_FROST,
    PALETTES,
    TERRACOTTA_WARM,
    ansi_colors,
    contrast_fg,
    fuzzel_hex,
    hypr_rgba,
    kdl_hex,
    normalize_hex,
    with_alpha,
)
from ephemeros_dots.schema import default_config, set_bind_value, set_config_value


def strip_jsonc(text: str) -> str:
    return "\n".join(
        line for line in text.splitlines() if not line.strip().startswith("//")
    )


class PaletteTests(unittest.TestCase):
    def test_four_palettes_with_one_light(self):
        self.assertEqual(len(PALETTES), 4)
        self.assertTrue(EDITORIAL_LIGHT.is_light)
        self.assertEqual(
            sorted(p.id for p in PALETTES.values()),
            ["editorial-light", "midnight-indigo", "nordic-frost", "terracotta-warm"],
        )

    def test_normalize_hex(self):
        self.assertEqual(normalize_hex("abc"), "#aabbcc")
        self.assertEqual(normalize_hex("#AABBCC"), "#aabbcc")
        with self.assertRaises(ValueError):
            normalize_hex("")
        with self.assertRaises(ValueError):
            normalize_hex("#12")

    def test_color_format_helpers(self):
        self.assertEqual(hypr_rgba("#6cc4e8", 1.0), "rgba(6cc4e8ff)")
        self.assertEqual(kdl_hex("#6cc4e8", 0.5), "#6cc4e880")
        self.assertEqual(fuzzel_hex("#6cc4e8", 1.0), "6cc4e8ff")
        self.assertEqual(with_alpha("#000000", 0.5), "rgba(0, 0, 0, 0.5)")
        self.assertEqual(contrast_fg("#f6f3ec"), "#1f2428")

    def test_ansi_colors_sixteen(self):
        colors = ansi_colors(NORDIC_FROST)
        self.assertEqual(len(colors), 16)
        for color in colors:
            self.assertRegex(color, r"^#[0-9a-f]{6}$")

    def test_effective_palette_accent_override(self):
        config = default_config()
        set_config_value(config, "look.accent", "#ff0000")
        pal = renderers.effective_palette(config)
        self.assertEqual(pal.accent, "#ff0000")
        self.assertEqual(pal.id, config["look"]["palette"])
        self.assertEqual(pal.label, NORDIC_FROST.label)


class RenderedTreeTests(unittest.TestCase):
    """Full render into a tmp tree; structure + validity of every format."""

    SIZE = (48, 32)

    def setUp(self):
        self.config = default_config()
        self.pal = renderers.effective_palette(self.config)
        self.root = Path(tempfile.mkdtemp(prefix="dots-render-"))
        self.rels = renderers.render_all(
            self.config, self.root, wallpaper_size=self.SIZE
        )
        self.files = {
            rel: (self.root / rel).read_text(encoding="utf-8")
            for rel in self.rels
            if rel != renderers.WALLPAPER_REL
        }

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def read(self, rel: str) -> str:
        return self.files[rel]

    def test_fourteen_files_written(self):
        self.assertEqual(len(self.rels), 14)
        for rel in self.rels:
            self.assertTrue((self.root / rel).is_file(), rel)

    def test_hyprland_lua_balanced_and_complete(self):
        lua = self.read("hypr/.config/hypr/hyprland.lua")
        self.assertEqual(lua.count("{"), lua.count("}"))
        self.assertEqual(lua.count("("), lua.count(")"))
        for call in (
            "hl.config(",
            "hl.bind(",
            "hl.on(",
            "hl.curve(",
            "hl.animation(",
            "hl.layer_rule(",
        ):
            self.assertIn(call, lua)
        self.assertIn("rounding         = 12", lua)
        self.assertIn(f'"{hypr_rgba(self.pal.accent, 1.0)}"', lua)

    def test_hyprland_conf_balanced_with_binds(self):
        conf = self.read("hypr/.config/hypr/hyprland.conf")
        self.assertEqual(conf.count("{"), conf.count("}"))
        self.assertIn("gaps_in = 4", conf)
        self.assertIn("layerrule = blur, waybar", conf)
        self.assertIn("bind = SUPER, Return, exec, kitty", conf)
        self.assertIn("bind = SUPER SHIFT, 1, movetoworkspace, 1", conf)

    def test_niri_kdl_balanced_with_shared_binds(self):
        kdl = self.read("niri/.config/niri/config.kdl")
        self.assertEqual(kdl.count("{"), kdl.count("}"))
        self.assertIn('spawn-at-startup "waybar"', kdl)
        self.assertIn('spawn-at-startup "swaync"', kdl)
        self.assertIn("awww-daemon", kdl)
        self.assertIn("swww-daemon", kdl)
        self.assertIn("corner-radius 12", kdl)
        self.assertIn(f'color "{kdl_hex(self.pal.accent, 1.0)}"', kdl)
        self.assertIn('Mod+Return { spawn "kitty"; }', kdl)
        self.assertIn("Mod+Shift+1 { move-column-to-workspace 1; }", kdl)
        self.assertIn("Mod+Q { close-window; }", kdl)

    def test_waybar_config_is_valid_jsonc_with_both_workspace_modules(self):
        config = json.loads(strip_jsonc(self.read("waybar/.config/waybar/config.jsonc")))
        self.assertIn("hyprland/workspaces", config["modules-left"])
        self.assertIn("niri/workspaces", config["modules-left"])
        for module in (
            config["modules-left"]
            + config["modules-center"]
            + config["modules-right"]
        ):
            self.assertIn(module, config)

    def test_waybar_css_balanced_and_frosted(self):
        css = self.read("waybar/.config/waybar/style.css")
        self.assertEqual(css.count("{"), css.count("}"))
        self.assertIn("border-radius:", css)
        self.assertIn("rgba(", css)

    def test_swaync_config_is_valid_json(self):
        config = json.loads(self.read("swaync/.config/swaync/config.json"))
        self.assertIn("notifications", config["widgets"])
        self.assertIsInstance(config["widget-config"], dict)

    def test_swaync_css_balanced(self):
        css = self.read("swaync/.config/swaync/style.css")
        self.assertEqual(css.count("{"), css.count("}"))
        self.assertIn(".control-center", css)

    def test_fuzzel_ini_parses_with_palette(self):
        parser = configparser.ConfigParser()
        parser.read_string(self.read("fuzzel/.config/fuzzel/fuzzel.ini"))
        self.assertEqual(parser["border"]["radius"], "12")
        self.assertEqual(
            parser["colors"]["background"],
            fuzzel_hex(self.pal.bg, self.config["look"]["opacity"]),
        )
        self.assertEqual(parser["main"]["terminal"], "kitty")

    def test_kitty_conf_palette_colors(self):
        conf = self.read("kitty/.config/kitty/kitty.conf")
        self.assertIn(f"foreground            {self.pal.fg}", conf)
        self.assertIn(f"background            {self.pal.bg}", conf)
        self.assertIn(f"cursor           {self.pal.accent}", conf)
        self.assertIn("color15", conf)

    def test_wlogout_layout_is_json_with_six_buttons(self):
        layout = json.loads(self.read("wlogout/.config/wlogout/layout"))
        self.assertEqual(
            [button["label"] for button in layout],
            ["lock", "logout", "suspend", "hibernate", "reboot", "shutdown"],
        )
        self.assertTrue(all(button["action"] for button in layout))

    def test_wlogout_css_balanced(self):
        css = self.read("wlogout/.config/wlogout/style.css")
        self.assertEqual(css.count("{"), css.count("}"))
        self.assertIn("#shutdown", css)

    def test_gtk_settings_and_tokens(self):
        ini = self.read("ephemeros-dots/.config/gtk-3.0/settings.ini")
        parser = configparser.ConfigParser()
        parser.read_string(ini)
        self.assertEqual(parser["Settings"]["gtk-application-prefer-dark-theme"], "true")
        css = self.read("ephemeros-dots/.config/gtk-4.0/gtk.css")
        self.assertIn("@define-color accent_color", css)
        self.assertIn(f"@define-color window_bg_color {self.pal.bg};", css)

    def test_wallpaper_png_header_and_determinism(self):
        png = (self.root / renderers.WALLPAPER_REL).read_bytes()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", png[16:24]), self.SIZE)
        second = Path(tempfile.mkdtemp(prefix="dots-render-")) / "wp.png"
        from ephemeros_dots.palettes import render_wallpaper_png

        render_wallpaper_png(self.pal, second, size=self.SIZE)
        self.assertEqual(png, second.read_bytes())
        shutil.rmtree(second.parent, ignore_errors=True)

    def test_render_is_deterministic(self):
        other = Path(tempfile.mkdtemp(prefix="dots-render-"))
        rels = renderers.render_all(
            self.config, other, wallpaper_size=self.SIZE
        )
        for rel in rels:
            self.assertEqual(
                (self.root / rel).read_bytes(), (other / rel).read_bytes(), rel
            )
        shutil.rmtree(other, ignore_errors=True)


class PropagationTests(unittest.TestCase):
    """Edits must propagate identically into BOTH compositor outputs."""

    def test_look_edits_reach_hyprland_and_niri(self):
        config = default_config()
        set_config_value(config, "look.radius", 20)
        set_config_value(config, "look.gaps_in", 8)
        set_config_value(config, "look.gaps_out", 16)
        set_config_value(config, "look.opacity", 0.85)
        set_config_value(config, "look.blur", False)
        pal = renderers.effective_palette(config)

        lua = renderers.render_hypr_lua(config, pal)
        conf = renderers.render_hypr_conf(config, pal)
        kdl = renderers.render_niri_kdl(config, pal)
        css = renderers.render_waybar_css(config, pal)
        ini = renderers.render_fuzzel_ini(config, pal)

        self.assertIn("rounding         = 20", lua)
        self.assertIn("gaps_in          = 8", lua)
        self.assertIn("gaps_out         = 16", lua)
        self.assertIn("active_opacity   = 0.85", lua)
        self.assertIn("enabled  = false", lua)
        self.assertIn("rounding = 20", conf)
        self.assertIn("gaps_in = 8", conf)
        self.assertIn("corner-radius 20", kdl)
        self.assertIn("gaps 16", kdl)
        self.assertIn("opacity 0.85", kdl)
        self.assertIn("border-radius: 20px", css)
        self.assertIn("radius=20", ini)

    def test_palette_swap_recolors_every_output(self):
        config = default_config()
        set_config_value(config, "look.palette", "terracotta-warm")
        pal = renderers.effective_palette(config)
        self.assertEqual(pal.id, TERRACOTTA_WARM.id)

        lua = renderers.render_hypr_lua(config, pal)
        kdl = renderers.render_niri_kdl(config, pal)
        kitty = renderers.render_kitty_conf(config, pal)
        css = renderers.render_waybar_css(config, pal)

        self.assertIn("rgba(e06d44ff)", lua)
        self.assertIn("#e06d44ff", kdl)
        self.assertIn(TERRACOTTA_WARM.accent, kitty)
        self.assertIn(TERRACOTTA_WARM.accent, css)

    def test_accent_override_recolors_border_and_focus_ring(self):
        config = default_config()
        set_config_value(config, "look.accent", "#ff0000")
        pal = renderers.effective_palette(config)
        lua = renderers.render_hypr_lua(config, pal)
        kdl = renderers.render_niri_kdl(config, pal)
        self.assertIn("rgba(ff0000ff)", lua)
        self.assertIn("#ff0000ff", kdl)

    def test_command_edit_propagates_and_quotes(self):
        config = default_config()
        config["commands"]["terminal"] = "foot"
        config["commands"]["screenshot"] = 'grim -g "$(slurp)" - | wl-copy'
        pal = renderers.effective_palette(config)

        lua = renderers.render_hypr_lua(config, pal)
        conf = renderers.render_hypr_conf(config, pal)
        kdl = renderers.render_niri_kdl(config, pal)

        self.assertIn('hl.dsp.exec_cmd("foot")', lua)
        self.assertIn("bind = SUPER, Return, exec, foot", conf)
        self.assertIn('spawn "foot";', kdl)
        # double quotes inside commands are escaped per-language
        self.assertIn(
            'hl.dsp.exec_cmd("grim -g \\"$(slurp)\\" - | wl-copy")', lua
        )
        self.assertIn(
            'spawn "grim -g \\"$(slurp)\\" - | wl-copy";', kdl
        )

    def test_bind_edit_propagates_to_all_three(self):
        config = default_config()
        set_bind_value(config, "terminal", "Super+Ctrl", "T", "terminal")
        pal = renderers.effective_palette(config)

        lua = renderers.render_hypr_lua(config, pal)
        conf = renderers.render_hypr_conf(config, pal)
        kdl = renderers.render_niri_kdl(config, pal)

        self.assertIn("SUPER + CTRL + T", lua)
        self.assertIn("bind = SUPER CTRL, T, exec, kitty", conf)
        self.assertIn("Mod+Ctrl+T { spawn", kdl)

    def test_builtin_actions_translate_per_compositor(self):
        config = default_config()
        pal = renderers.effective_palette(config)

        lua = renderers.render_hypr_lua(config, pal)
        conf = renderers.render_hypr_conf(config, pal)
        kdl = renderers.render_niri_kdl(config, pal)

        self.assertIn("hl.dsp.window.close()", lua)
        self.assertIn("bind = SUPER, Q, killactive", conf)
        self.assertIn("Mod+Q { close-window; }", kdl)
        self.assertIn("hl.dsp.focus({ workspace = 3 })", lua)
        self.assertIn("bind = SUPER, 3, workspace, 3", conf)
        self.assertIn("Mod+3 { focus-workspace 3; }", kdl)
        self.assertIn("hl.dsp.window.move({ workspace = 2 })", lua)
        self.assertIn("bind = SUPER SHIFT, 2, movetoworkspace, 2", conf)
        self.assertIn("Mod+Shift+2 { move-column-to-workspace 2; }", kdl)

    def test_light_palette_flips_gtk_theme(self):
        config = default_config()
        set_config_value(config, "look.palette", "editorial-light")
        pal = renderers.effective_palette(config)
        ini = renderers.render_gtk_settings_ini(config, pal)
        self.assertIn("gtk-application-prefer-dark-theme=false", ini)
        css = renderers.render_gtk_css(config, pal)
        self.assertIn(f"window_bg_color {EDITORIAL_LIGHT.bg};", css)


if __name__ == "__main__":
    unittest.main()
