"""Application commands (tools/settings/help), shortcuts, and the system tray.

``FluentWindow`` has no ``menuBar()``, so the same command list feeds either
the navigation rail (Fluent shell) or a classic menu bar (native fallback).
"""

import os
from typing import Any, cast

from PySide6.QtGui import QCursor, QKeySequence, QShortcut

Config = cast(Any, None)
QAction = cast(Any, None)
QMenu = cast(Any, None)
QMessageBox = cast(Any, None)
QSystemTrayIcon = cast(Any, None)
ANALYTICS_AVAILABLE = False
BACKTESTER_AVAILABLE = False


def bind_runtime(**kwargs):
    globals().update(kwargs)


def _open_log_dir():
    """Open the log folder cross-platform (no-op when unavailable)."""
    try:
        from upbit_autotrader.ui.file_opener import open_local_path
    except ImportError:
        return
    try:
        log_dir = Config.LOG_DIR if Config is not None else ""
    except Exception:
        return
    if log_dir and os.path.exists(log_dir):
        open_local_path(log_dir)


def _show_about(self):
    QMessageBox.about(
        self,
        "정보",
        "Upbit Pro Algo-Trader v2.7\n\n"
        "업비트 OpenAPI 기반 24시간 코인 자동매매 프로그램\n\n"
        "변동성 돌파 전략 + MA 필터 + 트레일링 스톱",
    )


def _fill_tools_menu(self, menu) -> None:
    for label, handler, enabled in (
        ("백테스트 실행", self.run_backtest, BACKTESTER_AVAILABLE),
        ("거래 분석 리포트", self.generate_analytics_report, ANALYTICS_AVAILABLE),
        ("거래 내역 내보내기", self.export_trade_history, True),
        ("로그 폴더 열기", _open_log_dir, True),
    ):
        action = QAction(label, menu)
        action.triggered.connect(lambda _checked=False, run=handler: run())
        action.setEnabled(enabled)
        menu.addAction(action)


def _popup_tools_menu(self) -> None:
    menu = getattr(self, "_tools_menu", None)
    if menu is not None:
        menu.popup(QCursor.pos())


def _add_navigation_commands(self) -> bool:
    """Pin tools/settings/help to the bottom of the Fluent navigation rail."""
    navigation = getattr(self, "navigationInterface", None)
    if navigation is None:
        return False
    try:
        from qfluentwidgets import FluentIcon as FIF
        from qfluentwidgets import NavigationItemPosition
    except ImportError:
        return False
    self._tools_menu = QMenu(self)
    _fill_tools_menu(self, self._tools_menu)
    for key, icon, label, handler in (
        ("command_tools", FIF.DEVELOPER_TOOLS, "도구", lambda: _popup_tools_menu(self)),
        ("command_settings", FIF.SETTING, "시스템 설정", self.show_settings),
        ("command_help", FIF.HELP, "도움말", self.show_help),
    ):
        navigation.addItem(
            routeKey=key,
            icon=icon,
            text=label,
            onClick=lambda *_args, run=handler: run(),
            selectable=False,
            position=NavigationItemPosition.BOTTOM,
            tooltip=label,
        )
    return True


def _switch_page(self, index: int) -> None:
    stack = getattr(self, "stackedWidget", None)
    if stack is not None and index < stack.count():
        self.switchTo(stack.widget(index))


def install_shortcuts(self) -> None:
    """Keyboard access to pages and commands. Orders have no shortcut on purpose."""
    bindings = [
        ("F1", self.show_help),
        ("F5", self.refresh_trading_view),
        ("Ctrl+S", self.save_settings_with_feedback),
        ("Ctrl+,", self.show_settings),
    ]
    for index in range(self.stackedWidget.count()):
        bindings.append((f"Ctrl+{index + 1}", lambda i=index: _switch_page(self, i)))
    for sequence, handler in bindings:
        shortcut = QShortcut(QKeySequence(sequence), self)
        shortcut.activated.connect(lambda run=handler: run())


def create_menu_bar(self):
    install_shortcuts(self)
    if _add_navigation_commands(self):
        return
    menubar = self.menuBar() if hasattr(self, "menuBar") else None
    if menubar is None:
        return

    file_menu = menubar.addMenu("파일")
    action_settings = QAction("시스템 설정", self)
    action_settings.triggered.connect(lambda _checked=False: self.show_settings())
    file_menu.addAction(action_settings)
    file_menu.addSeparator()
    action_exit = QAction("종료", self)
    action_exit.triggered.connect(self.close)
    file_menu.addAction(action_exit)

    _fill_tools_menu(self, menubar.addMenu("도구"))

    help_menu = menubar.addMenu("도움말")
    action_help = QAction("사용 가이드", self)
    action_help.triggered.connect(lambda _checked=False: self.show_help())
    help_menu.addAction(action_help)
    action_about = QAction("정보", self)
    action_about.triggered.connect(lambda _checked=False: _show_about(self))
    help_menu.addAction(action_about)


def setup_tray(self):
    self.tray_icon = QSystemTrayIcon(parent=self)
    style = self.style()
    if style is None:
        return
    self.tray_icon.setIcon(style.standardIcon(style.StandardPixmap.SP_ComputerIcon))
    self.tray_icon.setToolTip("Upbit Pro Trader v2.7")

    tray_menu = QMenu()
    for label, handler in (
        ("열기", self.show_from_tray),
        ("숨기기", self.hide),
        (None, None),
        ("매매 시작", self.start_trading),
        ("매매 중지", self.stop_trading),
        (None, None),
        ("프로그램 종료", self.force_quit),
    ):
        if label is None or handler is None:
            tray_menu.addSeparator()
            continue
        action = QAction(label, self)
        action.triggered.connect(lambda _checked=False, run=handler: run())
        tray_menu.addAction(action)

    self.tray_icon.setContextMenu(tray_menu)
    self.tray_icon.activated.connect(self.on_tray_activated)
    self.tray_icon.show()


def on_tray_activated(self, reason):
    if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
        self.show_from_tray()


def show_from_tray(self):
    self.show()
    self.activateWindow()
    self.raise_()


def force_quit(self):
    self.system_settings["minimize_to_tray"] = False
    self.close()
