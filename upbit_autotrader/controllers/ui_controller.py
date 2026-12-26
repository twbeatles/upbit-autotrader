from PySide6.QtGui import QAction
from PySide6.QtWidgets import QDialog, QMenu, QMessageBox, QSystemTrayIcon

from upbit_autotrader.controllers._type_support import ControllerTypeBase
from upbit_autotrader.controllers.ui_parts import (
    dashboard_ops as _dashboard_ops,
)
from upbit_autotrader.controllers.ui_parts import (
    layout_ops as _layout_ops,
)
from upbit_autotrader.controllers.ui_parts import (
    menu_tray_ops as _menu_tray_ops,
)
from upbit_autotrader.controllers.ui_parts import (
    order_ticket_ops as _order_ticket_ops,
)
from upbit_autotrader.controllers.ui_parts import (
    preset_ops as _preset_ops,
)
from upbit_autotrader.controllers.ui_parts import (
    strategy_tab_ops as _strategy_tab_ops,
)
from upbit_autotrader.controllers.ui_parts import (
    trading_view_ops as _trading_view_ops,
)
from upbit_autotrader.controllers.ui_sections import build_advanced_tab, build_ops_tab
from upbit_autotrader.core.config import Config
from upbit_autotrader.ui.dialog_fallbacks import (
    HelpDialog,
    PresetManagerDialog,
    SettingsDialog,
)

try:
    from upbit_autotrader.ui.dialogs import (
        DARK_STYLESHEET,
    )
    from upbit_autotrader.ui.dialogs import (
        HelpDialog as HelpDialogV3,
    )
    from upbit_autotrader.ui.dialogs import (
        PresetManagerDialog as PresetManagerDialogV3,
    )
    from upbit_autotrader.ui.dialogs import (
        SettingsDialog as SettingsDialogV3,
    )
except ImportError:
    DARK_STYLESHEET = ""
    HelpDialogV3 = None
    PresetManagerDialogV3 = None
    SettingsDialogV3 = None

try:
    from upbit_autotrader.analytics.trading_analytics import UpbitTradingAnalytics  # noqa: F401
    ANALYTICS_AVAILABLE = True
except ImportError:
    ANALYTICS_AVAILABLE = False

try:
    from upbit_autotrader.backtesting.backtester import (  # noqa: F401
        UpbitBacktestEngine,
        volatility_breakout_strategy,
    )
    BACKTESTER_AVAILABLE = True
except ImportError:
    BACKTESTER_AVAILABLE = False


class TraderUIController(ControllerTypeBase):
    create_dashboard = _dashboard_ops.create_dashboard
    create_navigation = _layout_ops.create_navigation
    create_strategy_tab = _strategy_tab_ops.create_strategy_tab
    create_trading_view = _trading_view_ops.build_trading_view
    refresh_trading_view = _trading_view_ops.refresh_trading_all
    save_settings_with_feedback = _preset_ops.save_settings_with_feedback
    create_order_ticket = _order_ticket_ops.build_order_ticket
    create_statistics_tab = _dashboard_ops.create_statistics_tab
    create_splitter = _layout_ops.create_splitter
    create_statusbar = _dashboard_ops.create_statusbar
    refresh_table_empty_state = _layout_ops.refresh_table_empty_state
    table_state_label = _layout_ops.table_state_label

    def init_ui(self):
        self._dark_stylesheet = DARK_STYLESHEET
        return _layout_ops.init_ui(self)

    def _notify_fluent(self, kind, title, message=""):
        """Reference-style InfoBar; native banner when Fluent is missing."""
        try:
            from qfluentwidgets import InfoBar, InfoBarPosition

            show = {
                "info": InfoBar.info,
                "success": InfoBar.success,
                "warning": InfoBar.warning,
                "error": InfoBar.error,
            }[kind]
            return show(
                title,
                message,
                parent=self,
                position=InfoBarPosition.TOP,
                duration=6000,
            )
        except Exception:
            from upbit_autotrader.ui.components.infobar import notify as _notify
            return _notify(self, title, message, kind)

    def notify_info(self, title, message=""):
        return self._notify_fluent("info", title, message)

    def notify_success(self, title, message=""):
        return self._notify_fluent("success", title, message)

    def notify_warning(self, title, message=""):
        return self._notify_fluent("warning", title, message)

    def notify_error(self, title, message=""):
        return self._notify_fluent("error", title, message)

    def create_ops_tab(self):
        return build_ops_tab(self)

    def create_advanced_tab(self):
        return build_advanced_tab(self)

    def _bind_menu_runtime(self):
        _menu_tray_ops.bind_runtime(
            Config=Config,
            QAction=QAction,
            QMenu=QMenu,
            QMessageBox=QMessageBox,
            QSystemTrayIcon=QSystemTrayIcon,
            ANALYTICS_AVAILABLE=ANALYTICS_AVAILABLE,
            BACKTESTER_AVAILABLE=BACKTESTER_AVAILABLE,
        )

    def create_menu_bar(self):
        self._bind_menu_runtime()
        return _menu_tray_ops.create_menu_bar(self)

    def setup_tray(self):
        self._bind_menu_runtime()
        return _menu_tray_ops.setup_tray(self)

    def on_tray_activated(self, reason):
        self._bind_menu_runtime()
        return _menu_tray_ops.on_tray_activated(self, reason)

    def show_from_tray(self):
        self._bind_menu_runtime()
        return _menu_tray_ops.show_from_tray(self)

    def force_quit(self):
        self._bind_menu_runtime()
        return _menu_tray_ops.force_quit(self)

    def _bind_preset_runtime(self):
        _preset_ops.bind_runtime(
            Config=Config,
            QDialog=QDialog,
            PresetManagerDialog=PresetManagerDialog,
            PresetManagerDialogV3=PresetManagerDialogV3,
            HelpDialog=HelpDialog,
            HelpDialogV3=HelpDialogV3,
            SettingsDialog=SettingsDialog,
            SettingsDialogV3=SettingsDialogV3,
        )

    def open_preset_manager(self):
        self._bind_preset_runtime()
        return _preset_ops.open_preset_manager(self)

    def apply_preset_values(self, preset):
        self._bind_preset_runtime()
        return _preset_ops.apply_preset_values(self, preset)

    def _paper_no_login_allowed(self):
        self._bind_preset_runtime()
        return _preset_ops._paper_no_login_allowed(self)

    def refresh_trade_action_buttons(self):
        self._bind_preset_runtime()
        return _preset_ops.refresh_trade_action_buttons(self)

    def show_help(self):
        self._bind_preset_runtime()
        return _preset_ops.show_help(self)

    def show_settings(self):
        self._bind_preset_runtime()
        return _preset_ops.show_settings(self)
