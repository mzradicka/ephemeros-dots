"""``ephemeros-dots-settings`` — live PySide6 settings manager.

A sleek, Lucid-inspired window whose own QSS re-themes itself from the
active palette (including the light ``editorial-light`` theme) while you
edit.  Pressing *Apply & Live Reload* saves the config and funnels it
through the exact same pipeline as ``ephemeros-dotsctl``: render ->
stow-deploy -> live reload.

Runs headless via ``QT_QPA_PLATFORM=offscreen`` for testing.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .cli import run_apply
from .palettes import (
    PALETTES,
    Palette,
    border_color,
    contrast_fg,
    critical_color,
    muted_fg,
    normalize_hex,
    success_color,
    surface,
    surface2,
    warning_color,
)
from .schema import (
    COMMANDS,
    MOD_CHOICES,
    DotsValidationError,
    builtin_actions,
    config_path_for,
    default_config,
    load_config,
    parse_value,
    save_config,
    validate_config,
)


# ---------------------------------------------------------------------------
# QSS theming
# ---------------------------------------------------------------------------

def _qss_color(color: str, alpha: float = 1.0) -> str:
    """QSS-safe ``#aarrggbb`` color."""
    body = normalize_hex(color)[1:]
    a = max(0.0, min(1.0, float(alpha)))
    return f"#{int(round(a * 255)):02x}{body}"


def build_qss(
    pal: Palette,
    *,
    font: str = "JetBrainsMono Nerd Font",
    ui_font: str = "Inter",
    radius: int = 12,
    border_size: int = 2,
    opacity: float = 0.92,
) -> str:
    """Full application stylesheet derived from the active palette."""
    bg = _qss_color(pal.bg, min(1.0, opacity + 0.05))
    fg = _qss_color(pal.fg)
    card = _qss_color(surface(pal))
    card2 = _qss_color(surface2(pal))
    edge = _qss_color(border_color(pal), 0.65)
    accent = _qss_color(pal.accent)
    accent2 = _qss_color(pal.accent2)
    muted = _qss_color(muted_fg(pal))
    on_accent = _qss_color(contrast_fg(pal.accent))
    ok_col = _qss_color(success_color(pal))
    warn = _qss_color(warning_color(pal))
    crit = _qss_color(critical_color(pal))
    small = max(radius - 4, 2)
    pill = max(radius - 3, 2)
    return f"""
* {{
    font-family: "{ui_font}";
    font-size: 13px;
}}
QMainWindow, QDialog {{
    background: {bg};
    color: {fg};
}}
QLabel {{
    color: {fg};
    background: transparent;
}}
QGroupBox {{
    font-weight: 600;
    border: {border_size}px solid {edge};
    border-radius: {radius}px;
    margin-top: 12px;
    padding: 10px 8px 8px 8px;
    background: {card};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {accent};
}}
QLineEdit, QSpinBox, QComboBox {{
    background: {card2};
    color: {fg};
    border: 1px solid {edge};
    border-radius: {small}px;
    padding: 4px 8px;
    selection-background-color: {accent};
    selection-color: {on_accent};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {accent};
}}
QComboBox QAbstractItemView {{
    background: {card2};
    color: {fg};
    selection-background-color: {accent};
    selection-color: {on_accent};
    border: 1px solid {edge};
}}
QPushButton {{
    background: {card2};
    color: {fg};
    border: 1px solid {edge};
    border-radius: {small}px;
    padding: 6px 14px;
}}
QPushButton:hover {{
    border-color: {accent};
    color: {accent};
}}
QPushButton:pressed {{
    background: {accent};
    color: {on_accent};
}}
QPushButton#applyButton {{
    background: {accent};
    color: {on_accent};
    border: none;
    font-weight: 700;
    padding: 8px 18px;
    border-radius: {pill}px;
}}
QPushButton#applyButton:hover {{
    background: {accent2};
    color: {on_accent};
}}
QTabWidget::pane {{
    border: 1px solid {edge};
    border-radius: {radius}px;
    background: {card};
}}
QTabBar::tab {{
    background: {card2};
    color: {muted};
    padding: 8px 18px;
    margin-right: 2px;
    border-top-left-radius: {small}px;
    border-top-right-radius: {small}px;
}}
QTabBar::tab:selected {{
    background: {accent};
    color: {on_accent};
}}
QSlider::groove:horizontal {{
    height: 6px;
    border-radius: 3px;
    background: {card2};
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -5px 0;
    border-radius: 8px;
    background: {accent};
}}
QSlider::sub-page:horizontal {{
    background: {accent2};
    border-radius: 3px;
}}
QTableWidget {{
    font-family: "{font}";
    background: {card};
    color: {fg};
    gridline-color: {edge};
    border: 1px solid {edge};
    border-radius: {radius}px;
}}
QHeaderView::section {{
    background: {card2};
    color: {muted};
    border: none;
    border-right: 1px solid {edge};
    padding: 4px 8px;
}}
QTableWidget::item:selected {{
    background: {accent};
    color: {on_accent};
}}
QStatusBar {{
    background: {card2};
    color: {muted};
}}
QFrame#paletteCard {{
    background: {card};
    border: {border_size}px solid {edge};
    border-radius: {radius}px;
    padding: 8px;
}}
QFrame#paletteCard:hover {{
    border-color: {accent2};
}}
QFrame#paletteCard[active="true"] {{
    border-color: {accent};
    background: {card2};
}}
QToolTip {{
    background: {card2};
    color: {fg};
    border: 1px solid {accent};
    border-radius: 6px;
    padding: 4px;
}}
"""


class PaletteCard(QFrame):
    """Clickable palette swatch card."""

    activated = Signal(str)

    def __init__(self, pal: Palette, parent: QWidget | None = None):
        super().__init__(parent)
        self.pal = pal
        self.setObjectName("paletteCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(88)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)

        def swatch(color: str) -> str:
            return (
                f'<span style="background-color:{color}; color:{color};'
                '">&nbsp;&nbsp;&nbsp;&nbsp;</span>'
            )

        title = QLabel(f"<b>{pal.label}</b>")
        title.setAlignment(Qt.AlignCenter)
        swatches = QLabel(
            swatch(pal.bg) + swatch(pal.fg) + swatch(pal.accent) + swatch(pal.accent2)
        )
        swatches.setAlignment(Qt.AlignCenter)
        kind = QLabel("light" if pal.is_light else "dark")
        kind.setAlignment(Qt.AlignCenter)
        for w in (title, swatches, kind):
            layout.addWidget(w)
        self.setToolTip(
            f"{pal.label} — bg {pal.bg} / fg {pal.fg} / accent {pal.accent}"
        )

    def set_active(self, active: bool) -> None:
        self.setProperty("active", bool(active))
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.activated.emit(self.pal.id)
        super().mouseReleaseEvent(event)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------

class SettingsWindow(QMainWindow):
    """Two-tab settings manager: Look + Commands & Keybinds."""

    def __init__(
        self,
        config: dict,
        *,
        config_path: str | Path,
        home: str | Path,
        state_dir: str | Path,
        compositor: str = "auto",
    ):
        super().__init__()
        self.config = json.loads(json.dumps(config))
        self.config_path = Path(config_path)
        self.home = Path(home)
        self.state_dir = Path(state_dir)
        self.compositor = compositor
        self.active_id = self.config["look"]["palette"]
        self.last_qss = ""

        self.setWindowTitle("Ephemeros Dots — Settings")
        self.setMinimumSize(880, 640)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_look_tab(), "Look")
        self.tabs.addTab(self._build_commands_tab(), "Commands && Keybinds")
        self.setCentralWidget(self.tabs)

        self.statusBar().showMessage("Ready — press Apply & Live Reload to deploy changes")
        self._refresh()
        self.apply_theme()

    # --- Look tab -------------------------------------------------------

    def _build_look_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(12)

        pal_box = QGroupBox("Palette")
        grid = QGridLayout(pal_box)
        grid.setSpacing(8)
        self.cards: dict[str, PaletteCard] = {}
        for i, pal in enumerate(PALETTES.values()):
            card = PaletteCard(pal)
            card.activated.connect(self._select_palette)
            self.cards[pal.id] = card
            grid.addWidget(card, i // 2, i % 2)
        root.addWidget(pal_box)

        style_box = QGroupBox("Surfaces && Feel")
        form = QFormLayout(style_box)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setVerticalSpacing(10)

        accent_row = QHBoxLayout()
        accent_row.setContentsMargins(0, 0, 0, 0)
        self.accent_edit = QLineEdit()
        self.accent_edit.setMinimumHeight(28)
        self.accent_edit.setPlaceholderText("#rrggbb (empty = palette default)")
        accent_row.addWidget(self.accent_edit, stretch=1)
        pick_btn = QPushButton("Pick…")
        pick_btn.clicked.connect(self._pick_accent)
        accent_row.addWidget(pick_btn)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self.accent_edit.clear)
        accent_row.addWidget(clear_btn)
        accent_wrap = QWidget()
        accent_wrap.setLayout(accent_row)
        form.addRow("Accent override", accent_wrap)

        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(60, 100)
        self.opacity_slider.setValue(92)
        self.opacity_label = QLabel("0.92")
        self.opacity_slider.valueChanged.connect(
            lambda value: self.opacity_label.setText(f"{value / 100:.2f}")
        )
        op_row = QHBoxLayout()
        op_row.setContentsMargins(0, 0, 0, 0)
        op_row.addWidget(self.opacity_slider, stretch=1)
        op_row.addWidget(self.opacity_label)
        op_wrap = QWidget()
        op_wrap.setLayout(op_row)
        form.addRow("Opacity", op_wrap)

        self.radius_spin = QSpinBox()
        self.radius_spin.setMinimumHeight(28)
        self.radius_spin.setRange(0, 24)
        form.addRow("Corner radius", self.radius_spin)

        gaps_row = QHBoxLayout()
        gaps_row.setContentsMargins(0, 0, 0, 0)
        self.gaps_in_spin = QSpinBox()
        self.gaps_in_spin.setMinimumHeight(28)
        self.gaps_in_spin.setRange(0, 24)
        self.gaps_out_spin = QSpinBox()
        self.gaps_out_spin.setMinimumHeight(28)
        self.gaps_out_spin.setRange(0, 32)
        gaps_row.addWidget(self.gaps_in_spin)
        gaps_row.addWidget(QLabel("inner / outer"))
        gaps_row.addWidget(self.gaps_out_spin)
        gaps_wrap = QWidget()
        gaps_wrap.setLayout(gaps_row)
        form.addRow("Gaps", gaps_wrap)

        self.border_spin = QSpinBox()
        self.border_spin.setMinimumHeight(28)
        self.border_spin.setRange(1, 4)
        form.addRow("Border size", self.border_spin)

        self.blur_check = QCheckBox("Blur (frosted glass)")
        form.addRow("", self.blur_check)
        root.addWidget(style_box)

        typo_box = QGroupBox("Typography && Wallpaper")
        typo_form = QFormLayout(typo_box)
        typo_form.setVerticalSpacing(10)
        self.font_edit = QLineEdit()
        self.font_edit.setMinimumHeight(28)
        self.ui_font_edit = QLineEdit()
        self.ui_font_edit.setMinimumHeight(28)
        typo_form.addRow("Mono font", self.font_edit)
        typo_form.addRow("UI font", self.ui_font_edit)

        wall_row = QHBoxLayout()
        wall_row.setContentsMargins(0, 0, 0, 0)
        self.wallpaper_edit = QLineEdit()
        self.wallpaper_edit.setMinimumHeight(28)
        self.wallpaper_edit.setPlaceholderText("custom image path (empty = rendered wallpaper)")
        wall_row.addWidget(self.wallpaper_edit, stretch=1)
        browse_btn = QPushButton("Browse…")
        browse_btn.clicked.connect(self._browse_wallpaper)
        wall_row.addWidget(browse_btn)
        wall_wrap = QWidget()
        wall_wrap.setLayout(wall_row)
        typo_form.addRow("Wallpaper", wall_wrap)
        root.addWidget(typo_box)

        apply_row = QHBoxLayout()
        apply_row.addStretch(1)
        look_apply = QPushButton("Apply && Live Reload")
        look_apply.setObjectName("applyButton")
        look_apply.clicked.connect(self._on_apply_clicked)
        apply_row.addWidget(look_apply)
        root.addLayout(apply_row)
        root.addStretch(1)
        scroll.setWidget(page)
        return scroll

    # --- Commands & Keybinds tab ----------------------------------------

    def _build_commands_tab(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setSpacing(10)

        cmd_box = QGroupBox("Commands")
        form = QFormLayout(cmd_box)
        self.command_edits: dict[str, QLineEdit] = {}
        for key in COMMANDS:
            edit = QLineEdit()
            self.command_edits[key] = edit
            form.addRow(key.replace("_", " ").title(), edit)
        root.addWidget(cmd_box)

        bind_box = QGroupBox("Keybinds")
        bind_layout = QVBoxLayout(bind_box)
        self.bind_table = QTableWidget(0, 5)
        self.bind_table.setHorizontalHeaderLabels(
            ["ID", "Label", "Mod", "Key", "Command"]
        )
        header = self.bind_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setStretchLastSection(True)
        self.bind_table.verticalHeader().setVisible(False)
        bind_layout.addWidget(self.bind_table)

        btn_row = QHBoxLayout()
        reset_btn = QPushButton("Reset Defaults")
        reset_btn.clicked.connect(self._reset_defaults)
        btn_row.addWidget(reset_btn)
        btn_row.addStretch(1)
        apply_btn = QPushButton("Apply && Live Reload")
        apply_btn.setObjectName("applyButton")
        apply_btn.clicked.connect(self._on_apply_clicked)
        btn_row.addWidget(apply_btn)
        bind_layout.addLayout(btn_row)

        root.addWidget(bind_box, stretch=1)
        return page

    def _fill_bind_table(self, binds: list[dict]) -> None:
        self.bind_table.setRowCount(len(binds))
        self._mod_combos: list[QComboBox] = []
        self._command_combos: list[QComboBox] = []
        command_choices = list(COMMANDS) + builtin_actions()
        for row, bind in enumerate(binds):
            id_item = QTableWidgetItem(bind["id"])
            id_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            label_item = QTableWidgetItem(bind["label"])
            label_item.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            mod_combo = QComboBox()
            mod_items = list(MOD_CHOICES)
            if bind["mod"] not in mod_items:
                mod_items.append(bind["mod"])
            mod_combo.addItems(mod_items)
            mod_combo.setCurrentText(bind["mod"])
            key_item = QTableWidgetItem(bind["key"])
            command_combo = QComboBox()
            command_combo.addItems(command_choices)
            command_combo.setCurrentText(bind["command_key"])
            self.bind_table.setItem(row, 0, id_item)
            self.bind_table.setItem(row, 1, label_item)
            self.bind_table.setCellWidget(row, 2, mod_combo)
            self.bind_table.setItem(row, 3, key_item)
            self.bind_table.setCellWidget(row, 4, command_combo)
            self._mod_combos.append(mod_combo)
            self._command_combos.append(command_combo)

    # --- Widget <-> config ----------------------------------------------

    def _refresh(self, config: dict | None = None) -> None:
        cfg = config or self.config
        look = cfg["look"]
        self.active_id = look["palette"]
        for pid, card in self.cards.items():
            card.set_active(pid == self.active_id)
        self.accent_edit.setText(str(look.get("accent") or ""))
        self.opacity_slider.setValue(int(round(float(look.get("opacity", 0.92)) * 100)))
        self.radius_spin.setValue(int(look.get("radius", 12)))
        self.gaps_in_spin.setValue(int(look.get("gaps_in", 4)))
        self.gaps_out_spin.setValue(int(look.get("gaps_out", 10)))
        self.border_spin.setValue(int(look.get("border_size", 2)))
        self.blur_check.setChecked(bool(look.get("blur", True)))
        self.font_edit.setText(str(look.get("font", "")))
        self.ui_font_edit.setText(str(look.get("ui_font", "")))
        self.wallpaper_edit.setText(str(look.get("wallpaper") or ""))
        for key, edit in self.command_edits.items():
            edit.setText(str(cfg["commands"].get(key, "")))
        self._fill_bind_table(cfg["keybinds"])

    def collect_config(self) -> dict:
        """Snapshot of every widget value as a fresh config dict."""
        cfg = json.loads(json.dumps(self.config))
        look = cfg["look"]
        look["palette"] = self.active_id
        look["accent"] = self.accent_edit.text().strip()
        look["opacity"] = round(self.opacity_slider.value() / 100.0, 2)
        look["radius"] = self.radius_spin.value()
        look["gaps_in"] = self.gaps_in_spin.value()
        look["gaps_out"] = self.gaps_out_spin.value()
        look["border_size"] = self.border_spin.value()
        look["blur"] = self.blur_check.isChecked()
        look["font"] = self.font_edit.text().strip()
        look["ui_font"] = self.ui_font_edit.text().strip()
        look["wallpaper"] = self.wallpaper_edit.text().strip()
        for key, edit in self.command_edits.items():
            cfg["commands"][key] = edit.text().strip()
        for row, bind in enumerate(cfg["keybinds"]):
            bind["mod"] = self._mod_combos[row].currentText()
            key_item = self.bind_table.item(row, 3)
            bind["key"] = (key_item.text() if key_item else bind["key"]).strip()
            bind["command_key"] = self._command_combos[row].currentText()
        return cfg

    # --- Theming --------------------------------------------------------

    def _preview_palette(self) -> Palette:
        pal = PALETTES[self.active_id]
        text = self.accent_edit.text().strip()
        if text:
            try:
                pal = replace(pal, accent=normalize_hex(text))
            except ValueError:
                pass
        return pal

    def apply_theme(self) -> str:
        """Re-theme the GUI from the currently selected palette + look values."""
        qss = build_qss(
            self._preview_palette(),
            font=self.font_edit.text().strip() or "JetBrainsMono Nerd Font",
            ui_font=self.ui_font_edit.text().strip() or "Inter",
            radius=self.radius_spin.value(),
            border_size=self.border_spin.value(),
            opacity=self.opacity_slider.value() / 100.0,
        )
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(qss)
        self.last_qss = qss
        return qss

    def _select_palette(self, pid: str) -> None:
        if pid not in PALETTES or pid == self.active_id:
            return
        self.active_id = pid
        for cid, card in self.cards.items():
            card.set_active(cid == pid)
        pal = PALETTES[pid]
        self.statusBar().showMessage(
            f"Palette: {pal.label} — press Apply & Live Reload to deploy"
        )
        self.apply_theme()

    def _pick_accent(self) -> None:
        current = QColor(self.accent_edit.text().strip() or PALETTES[self.active_id].accent)
        color = QColorDialog.getColor(current, self, "Accent override")
        if color.isValid():
            self.accent_edit.setText(color.name())
            self.apply_theme()

    def _browse_wallpaper(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose wallpaper", str(self.home), "Images (*.png *.jpg *.jpeg *.webp)"
        )
        if path:
            self.wallpaper_edit.setText(path)

    # --- Actions --------------------------------------------------------

    def apply_settings(self, *, live_reload: bool = True) -> dict:
        """Validate + save + render + deploy (+ reload). Raises on bad input."""
        config = self.collect_config()
        validate_config(config)
        save_config(config, self.config_path)
        summary = run_apply(
            config,
            home=self.home,
            state_dir=self.state_dir,
            compositor=self.compositor,
            do_reload=live_reload,
        )
        self.config = config
        self._refresh(config)
        self.apply_theme()
        pal = PALETTES[config["look"]["palette"]]
        self.statusBar().showMessage(
            f"Applied {pal.label} — rendered & deployed "
            f"({summary['deploy']['files']} files)"
        )
        return summary

    def _on_apply_clicked(self) -> None:
        try:
            self.apply_settings(live_reload=True)
        except DotsValidationError as exc:
            QMessageBox.warning(self, "Invalid settings", str(exc))

    def _reset_defaults(self) -> None:
        self.config = default_config()
        self._refresh(self.config)
        self.apply_theme()
        self.statusBar().showMessage(
            "Defaults restored — press Apply & Live Reload to deploy"
        )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ephemeros-dots-settings",
        description="Ephemeros Dots Settings — live palette, command and keybind manager.",
    )
    parser.add_argument(
        "--version", action="version", version=f"ephemeros-dots-settings {__version__}"
    )
    parser.add_argument("--config", dest="config_path", metavar="FILE")
    parser.add_argument("--home", metavar="DIR")
    parser.add_argument("--state-dir", metavar="DIR")
    parser.add_argument("--palette", metavar="ID", help="start with this palette selected")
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

    config = load_config(config_path, create=True)
    if args.palette:
        config["look"]["palette"] = parse_value("look.palette", args.palette)
        save_config(config, config_path)

    app = QApplication(sys.argv[:1] or ["ephemeros-dots-settings"])
    window = SettingsWindow(
        config, config_path=config_path, home=home, state_dir=state_dir
    )
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

