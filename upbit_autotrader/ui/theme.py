"""Central theme handling for the Upbit desktop UI.

Mirrors the srtgo ``ktrain.gui.theme`` pattern within the PySide6 binding:

- ``setup_app_theme(app)`` is called once from ``main()``; it applies the
  OS-driven theme (``Theme.AUTO`` equivalent) and installs a watcher.
- ``sync_system_theme()`` re-reads the OS theme via ``darkdetect``
  (falls back to the current stylesheet when unavailable) and reapplies
  the single token-based global stylesheet.
- ``configure_main_window(window)`` sizes the window from the available
  screen geometry (no fixed 1200x900 assumption) so 125%/150% DPI and
  sub-1080p screens keep working.

Only this module (plus ``design_tokens``) owns hex colors and global QSS.
Pages must not call ``setStyleSheet`` with inline color strings.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QFile, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QApplication, QListWidget, QTableWidget

from upbit_autotrader.ui import design_tokens as tokens

_DEFAULT_WINDOW_WIDTH = 1200
_DEFAULT_WINDOW_HEIGHT = 900
_MIN_WINDOW_WIDTH = 960
_MIN_WINDOW_HEIGHT = 680
_SCREEN_MARGIN = 40

_POLLED = False
_APPLIED_DARK: bool | None = None


def is_dark_mode() -> bool:
    """Best-effort OS dark-mode detection (darkdetect, else light)."""
    try:
        import darkdetect

        return darkdetect.theme() == "Dark"
    except Exception:
        return False


def preferred_window_size(avail_width: int, avail_height: int) -> tuple:
    """Default window size clamped to the available screen geometry."""
    width = min(_DEFAULT_WINDOW_WIDTH, max(_MIN_WINDOW_WIDTH, avail_width - _SCREEN_MARGIN))
    height = min(_DEFAULT_WINDOW_HEIGHT, max(_MIN_WINDOW_HEIGHT, avail_height - _SCREEN_MARGIN))
    return width, height


def _image_rule(selector: str, name: str, size: int) -> str:
    """QSS image rule from the Fluent icon resource; empty when unavailable."""
    try:
        import qfluentwidgets  # noqa: F401  (registers the Qt resource)
    except ImportError:
        return ""
    path = f":/qfluentwidgets/images/{name}.svg"
    if not QFile.exists(path):
        return ""
    return f"{selector} {{ image: url({path}); width: {size}px; height: {size}px; }}"


def build_stylesheet(dark: bool) -> str:
    """Single global stylesheet generated from design tokens."""
    c = tokens.palette(dark)
    tone = "white" if dark else "black"
    icons = "\n".join(
        (
            _image_rule("QComboBox::down-arrow", f"icons/ChevronDown_{tone}", 10),
            _image_rule(
                "QSpinBox::up-arrow, QDoubleSpinBox::up-arrow", f"spin_box/Up_{tone}", 9
            ),
            _image_rule(
                "QSpinBox::down-arrow, QDoubleSpinBox::down-arrow",
                f"spin_box/Down_{tone}",
                9,
            ),
            _image_rule("QCheckBox::indicator:checked", "check_box/Accept_white", 16),
        )
    )
    return f"""
QWidget {{
    background-color: {c['background']};
    color: {c['text_primary']};
    font-family: {tokens.FONT_FAMILY};
    font-size: {tokens.FONT_BODY}px;
}}
QLabel, QCheckBox {{
    background-color: transparent;
}}
QLabel[role="title"] {{
    font-size: {tokens.FONT_SECTION_TITLE}px;
    font-weight: 600;
}}
QLabel[role="secondary"] {{
    font-size: {tokens.FONT_SECONDARY}px;
    color: {c['text_secondary']};
}}
QLabel[role="metric"] {{
    font-weight: 600;
}}
QLabel[statusKind] {{
    font-weight: 600;
    color: {c['text_secondary']};
}}
QLabel[statusKind="success"] {{ color: {c['success']}; }}
QLabel[statusKind="warning"] {{ color: {c['warning']}; }}
QLabel[statusKind="error"] {{ color: {c['error']}; }}
QLabel[statusKind="info"] {{ color: {c['info']}; }}
QGroupBox {{
    background-color: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: {tokens.CARD_RADIUS}px;
    margin-top: {tokens.SPACE_LG}px;
    padding: {tokens.SPACE_XXS}px;
    font-size: {tokens.FONT_BODY}px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: {tokens.SPACE_XXS}px;
    background-color: transparent;
    color: {c['text_primary']};
}}
QLineEdit, QTextEdit, QListWidget, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: {tokens.SPACE_XXS}px {tokens.SPACE_XS}px;
    color: {c['text_primary']};
    selection-background-color: {tokens.ACCENT};
    selection-color: #ffffff;
}}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    min-height: {tokens.CONTROL_HEIGHT_SM - 10}px;
}}
QLineEdit:focus, QTextEdit:focus, QListWidget:focus, QComboBox:focus,
QSpinBox:focus, QDoubleSpinBox:focus, QTableWidget:focus {{
    border: 1px solid {c['accent_text']};
}}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
    color: {c['text_secondary']};
    background-color: {c['background']};
}}
QComboBox QLineEdit {{
    border: none;
    padding: 0;
    min-height: 0;
}}
QComboBox::drop-down {{
    subcontrol-origin: border;
    subcontrol-position: center right;
    border: none;
    width: {tokens.SPACE_LG}px;
}}
QComboBox QAbstractItemView {{
    background-color: {c['surface']};
    border: 1px solid {c['border']};
    selection-background-color: {tokens.ACCENT};
    selection-color: #ffffff;
    outline: none;
}}
QSpinBox, QDoubleSpinBox {{
    padding-right: {tokens.SPACE_LG}px;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: {tokens.SPACE_LG}px;
    border: none;
    background-color: transparent;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: {tokens.SPACE_LG}px;
    border: none;
    background-color: transparent;
}}
QCheckBox {{
    spacing: {tokens.SPACE_XS}px;
    min-height: {tokens.SPACE_LG}px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {c['control_border']};
    border-radius: 4px;
    background-color: {c['surface']};
}}
QCheckBox::indicator:hover, QCheckBox::indicator:focus {{
    border: 1px solid {c['accent_text']};
}}
QCheckBox::indicator:checked {{
    border: 1px solid {tokens.ACCENT};
    background-color: {tokens.ACCENT};
}}
QCheckBox:focus {{
    color: {c['accent_text']};
}}
QCheckBox:disabled {{
    color: {c['text_secondary']};
}}
QPushButton {{
    background-color: {c['surface_alt']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: {tokens.SPACE_XXS}px {tokens.SPACE_SM}px;
    color: {c['text_primary']};
    min-height: {tokens.CONTROL_HEIGHT_SM - 10}px;
}}
QPushButton:hover:!disabled, QPushButton:focus {{
    border: 1px solid {c['accent_text']};
}}
QPushButton:pressed {{
    background-color: {c['border']};
}}
QPushButton[primary="true"] {{
    background-color: {tokens.ACCENT};
    border: 1px solid {tokens.ACCENT};
    color: #ffffff;
    font-weight: 600;
}}
QPushButton[destructive="true"] {{
    background-color: {c['destructive']};
    border: 1px solid {c['destructive']};
    color: #ffffff;
    font-weight: 600;
}}
QPushButton[destructive="true"]:hover:!disabled {{
    background-color: {c['destructive_hover']};
}}
QPushButton[tradeBuy="true"] {{
    background-color: {tokens.TRADE_BUY};
    border: 1px solid {tokens.TRADE_BUY};
    color: #ffffff;
    font-weight: 600;
}}
QPushButton[tradeBuy="true"]:hover:!disabled {{
    background-color: {tokens.TRADE_BUY_HOVER};
}}
QPushButton[tradeSell="true"] {{
    background-color: {tokens.TRADE_SELL};
    border: 1px solid {tokens.TRADE_SELL};
    color: #ffffff;
    font-weight: 600;
}}
QPushButton[tradeSell="true"]:hover:!disabled {{
    background-color: {tokens.TRADE_SELL_HOVER};
}}
QPushButton[primary="true"]:focus, QPushButton[destructive="true"]:focus,
QPushButton[tradeBuy="true"]:focus, QPushButton[tradeSell="true"]:focus {{
    border: 2px solid {c['text_primary']};
}}
QPushButton:disabled, QPushButton[primary="true"]:disabled,
QPushButton[destructive="true"]:disabled, QPushButton[tradeBuy="true"]:disabled,
QPushButton[tradeSell="true"]:disabled {{
    background-color: {c['background']};
    border: 1px solid {c['border']};
    color: {c['text_secondary']};
}}
QTableWidget QPushButton {{
    padding: 0 {tokens.SPACE_XS}px;
    margin: 2px;
    min-height: 0;
}}
QTabWidget::pane {{
    border: 1px solid {c['border']};
    border-radius: {tokens.CARD_RADIUS}px;
    background-color: {c['surface']};
}}
QTabBar::tab {{
    padding: {tokens.SPACE_XS}px {tokens.SPACE_MD}px;
    margin-right: {tokens.SPACE_XXS}px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    color: {c['text_secondary']};
}}
QTabBar::tab:selected {{
    color: {c['text_primary']};
    background-color: {c['surface']};
    border: 1px solid {c['border']};
    border-bottom: none;
}}
QTableWidget {{
    background-color: {c['surface']};
    color: {c['text_primary']};
    border: 1px solid {c['border']};
    gridline-color: {c['border']};
    alternate-background-color: {c['surface_alt']};
    selection-background-color: {tokens.ACCENT};
    selection-color: #ffffff;
}}
QTableWidget::item {{
    padding: 0 {tokens.SPACE_XS}px;
}}
QHeaderView {{
    background-color: {c['surface_alt']};
}}
QHeaderView::section {{
    background-color: {c['surface_alt']};
    color: {c['text_secondary']};
    border: none;
    padding: {tokens.SPACE_XXS}px {tokens.SPACE_XS}px;
}}
QWidget#emptyState, QWidget#emptyState QLabel {{
    background-color: transparent;
}}
QScrollBar:vertical {{
    background-color: transparent;
    width: {tokens.SPACE_SM}px;
    margin: 0;
}}
QScrollBar:horizontal {{
    background-color: transparent;
    height: {tokens.SPACE_SM}px;
    margin: 0;
}}
QScrollBar::handle {{
    background-color: {c['control_border']};
    border-radius: 3px;
    margin: 3px;
}}
QScrollBar::handle:vertical {{ min-height: {tokens.SPACE_XL}px; }}
QScrollBar::handle:horizontal {{ min-width: {tokens.SPACE_XL}px; }}
QScrollBar::add-line, QScrollBar::sub-line {{
    width: 0;
    height: 0;
}}
QScrollBar::add-page, QScrollBar::sub-page {{
    background-color: transparent;
}}
QMenu {{
    background-color: {c['surface']};
    border: 1px solid {c['border']};
    padding: {tokens.SPACE_XXS}px;
}}
QMenu::item {{
    background-color: transparent;
    padding: {tokens.SPACE_XS}px {tokens.SPACE_LG}px;
}}
QMenu::item:selected {{
    background-color: {tokens.ACCENT};
    color: #ffffff;
}}
QMenu::item:disabled {{
    color: {c['text_secondary']};
}}
QWidget#navRail {{
    background-color: {c['surface']};
    border-right: 1px solid {c['border']};
}}
QPushButton[navItem="true"] {{
    background-color: transparent;
    border: 1px solid transparent;
    text-align: left;
    padding: {tokens.SPACE_XXS}px {tokens.SPACE_SM}px;
    color: {c['text_secondary']};
}}
QPushButton[navItem="true"]:hover {{
    background-color: {c['surface_alt']};
    color: {c['text_primary']};
}}
QPushButton[navItem="true"][navSelected="true"] {{
    background-color: {c['surface_alt']};
    color: {c['accent_text']};
    font-weight: 600;
}}
QStatusBar, QWidget#statusStrip {{
    background-color: {c['surface']};
}}
QStatusBar QLabel, QWidget#statusStrip QLabel {{
    font-size: {tokens.FONT_SECONDARY}px;
}}
QLabel[statCard="true"] {{
    background-color: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: {tokens.CARD_RADIUS}px;
    padding: {tokens.SPACE_MD}px;
    font-size: {tokens.FONT_SECTION_TITLE}px;
}}
QToolTip {{
    background-color: {c['surface']};
    color: {c['text_primary']};
    border: 1px solid {c['border']};
}}
{icons}
"""


def trade_color(direction: str) -> QColor:
    """Up/down text color for the active theme (``up`` or ``down``)."""
    return QColor(tokens.trade_text_colors(is_dark_mode())[direction])


def semantic_color(key: str) -> QColor:
    """Palette color for item views, which QSS cannot style per cell."""
    return QColor(tokens.palette(is_dark_mode())[key])


def apply_theme(target: Any, dark: bool | None = None) -> bool:
    """Apply the token stylesheet to the application. Returns dark flag."""
    global _APPLIED_DARK
    use_dark = is_dark_mode() if dark is None else bool(dark)
    try:
        target.setStyleSheet(build_stylesheet(use_dark))
        _APPLIED_DARK = use_dark
    except Exception:
        return use_dark
    return use_dark


def _recolor_items(root: Any, old_dark: bool, new_dark: bool) -> None:
    """Re-map cell colors, which are stored per item rather than in QSS."""
    old = {**tokens.palette(old_dark), **tokens.trade_text_colors(old_dark)}
    new = {**tokens.palette(new_dark), **tokens.trade_text_colors(new_dark)}
    keys = ("up", "down", "success", "warning", "error", "info", "highlight")
    mapping = {QColor(old[k]).name(): QColor(new[k]) for k in keys}

    def recolor(item: Any) -> None:
        if item is None:
            return
        foreground = mapping.get(item.foreground().color().name())
        if foreground is not None:
            item.setForeground(foreground)
        background = mapping.get(item.background().color().name())
        if background is not None:
            item.setBackground(background)

    for table in root.findChildren(QTableWidget):
        for row in range(table.rowCount()):
            for col in range(table.columnCount()):
                recolor(table.item(row, col))
    for listing in root.findChildren(QListWidget):
        for row in range(listing.count()):
            recolor(listing.item(row))


def sync_system_theme() -> None:
    """Re-apply the OS theme, only when it actually changed.

    The watcher polls, and restyling a full window takes long enough to
    stutter, so an unchanged theme must cost nothing.
    """
    app = QApplication.instance()
    if not isinstance(app, QApplication):
        return
    use_dark = is_dark_mode()
    previous = _APPLIED_DARK
    if previous == use_dark:
        return
    try:
        from qfluentwidgets import Theme, setTheme

        setTheme(Theme.DARK if use_dark else Theme.LIGHT)
    except Exception:
        pass
    apply_theme(app, dark=use_dark)
    if previous is not None:
        for widget in QApplication.topLevelWidgets():
            _recolor_items(widget, previous, use_dark)


def _install_theme_watcher(app: Any) -> None:
    global _POLLED
    hints = QGuiApplication.styleHints()
    if hints is not None and hasattr(hints, "colorSchemeChanged"):
        try:
            hints.colorSchemeChanged.connect(lambda _s: QTimer.singleShot(0, sync_system_theme))
        except Exception:
            pass
    if _POLLED:
        return
    _POLLED = True
    try:
        timer = QTimer(app)
        timer.timeout.connect(sync_system_theme)
        timer.start(3000)
    except Exception:
        pass


def setup_app_theme(app: Any) -> None:
    """Call once from ``main()`` right after creating the QApplication.

    Mirrors the reference (srtgo ``ktrain.gui.theme.setup_app_theme``):
    the Fluent theme follows the OS setting while the token stylesheet
    below keeps native widgets readable in both modes.
    """
    try:
        from qfluentwidgets import Theme, setTheme, setThemeColor

        setTheme(Theme.DARK if is_dark_mode() else Theme.LIGHT)
        setThemeColor(tokens.ACCENT)
    except Exception:
        pass
    apply_theme(app)
    _install_theme_watcher(app)


def configure_fluent_window(window: Any) -> None:
    """FluentWindow polish (mirrors the reference Mica workaround).

    The Mica backdrop breaks custom-painted widgets (price chart), so it
    stays off and the token stylesheet owns the background.
    """
    set_mica = getattr(window, "setMicaEffectEnabled", None)
    if callable(set_mica):
        try:
            set_mica(False)
        except Exception:
            pass


def configure_main_window(window: Any) -> None:
    """Responsive initial geometry from the available screen area."""
    try:
        screen = QGuiApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else None
        if avail is not None:
            width, height = preferred_window_size(avail.width(), avail.height())
        else:
            width, height = _DEFAULT_WINDOW_WIDTH, _DEFAULT_WINDOW_HEIGHT
        window.resize(width, height)
        window.setMinimumSize(
            min(_MIN_WINDOW_WIDTH, width),
            min(_MIN_WINDOW_HEIGHT, height),
        )
    except Exception:
        pass
