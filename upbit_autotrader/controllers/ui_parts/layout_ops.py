"""Main-window shell: dashboard + Fluent navigation rail + holdings/log splitter.

Fluent-style shell rules applied (DESKTOP_UI_DESIGN_RULES.md):
- spacing/margins come from design tokens (4/8/12/16/24/32 scale only)
- initial geometry follows the available screen area (responsive window)
- tabs use text + native style icons instead of emoji icons
- the holdings table owns an EmptyState overlay (initial/empty/error
  states are part of every page contract)
"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStyle,
    QTableWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from upbit_autotrader.core.config import Config
from upbit_autotrader.ui import design_tokens as tokens
from upbit_autotrader.ui import navigation
from upbit_autotrader.ui.components.empty_state import EmptyState
from upbit_autotrader.ui.components.tables import setup_table
from upbit_autotrader.ui.navigation import NavigationItemPosition
from upbit_autotrader.ui.theme import configure_fluent_window, configure_main_window

# Navigation pages: (factory method, text label, standard icon, rail position).
# Factories stay late-bound so pages keep building through the controller.
# Mirrors the reference MSFluentWindow layout: trading pages up top, the
# auxiliary operations page pinned to the bottom.
# Pages: (factory, label, fallback QStyle icon, reference Fluent icon, rail position).
NAV_LABELS = ("트레이딩", "전략 설정", "고급 설정", "거래 통계", "거래 내역", "입출금", "운영/수동검토")
TAB_DEFS = (
    ("create_trading_view", "트레이딩", "SP_ComputerIcon", "MARKET", NavigationItemPosition.TOP),
    ("create_strategy_tab", "전략 설정", "SP_FileDialogDetailedView", "ROBOT", NavigationItemPosition.TOP),
    ("create_advanced_tab", "고급 설정", "SP_FileDialogContentsView", "EDIT", NavigationItemPosition.TOP),
    ("create_statistics_tab", "거래 통계", "SP_FileDialogInfoView", "PIE_SINGLE", NavigationItemPosition.TOP),
    ("create_history_tab", "거래 내역", "SP_FileDialogListView", "HISTORY", NavigationItemPosition.TOP),
    ("create_transfer_tab", "입출금", "SP_ArrowDown", "SYNC", NavigationItemPosition.TOP),
    ("create_ops_tab", "운영/수동검토", "SP_ToolBarHorizontalExtensionButton", "CHECKBOX", NavigationItemPosition.BOTTOM),
)


def _fluent_window_base():
    """Reference window class (None when unusable: missing or wrong binding)."""
    from upbit_autotrader.ui.qt_compat import fluent_window_base

    return fluent_window_base()


def _is_fluent_window(host) -> bool:
    base = _fluent_window_base()
    return base is not None and isinstance(host, base)

TABLE_COLUMNS = [
    "코인명",
    "현재가",
    "목표가",
    "MA(5)",
    "상태",
    "보유수량",
    "매입가",
    "수익률",
    "최고수익률",
    "투자금",
    "매수",
    "매도",
]

# Numeric columns right-align, the status column centers (rules section 14).
NUMERIC_COLUMNS = frozenset({1, 2, 3, 5, 6, 7, 8, 9})
CENTERED_COLUMNS = frozenset({4})
ROW_BUTTON_COLUMNS = (10, 11)
# Peak return gives way first when space runs out; names and prices never do.
FLEXIBLE_COLUMN = 8
ROW_BUTTON_WIDTH = 60

NAV_EXPAND_WIDTH = 184
NAV_LABEL_MIN_WINDOW_WIDTH = 1120


def _tab_icon(widget: QWidget, name: str):
    try:
        style = widget.style()
        if style is None:
            return None
        return style.standardIcon(getattr(QStyle.StandardPixmap, name))
    except Exception:
        return None


def init_ui(self):
    """Assemble the main window (reference MSFluentWindow flow when available).

    With the Fluent dependency the window itself is the navigation shell and
    pages register through ``addSubInterface`` exactly like the reference
    main window; without it we fall back to the native rail container.
    """
    self.setWindowTitle("Upbit Pro Algo-Trader v2.7 [24H 코인 자동매매]")
    configure_main_window(self)
    configure_fluent_window(self)

    if _is_fluent_window(self):
        _register_pages(self, fluent=True)
        self.navigationInterface.setExpandWidth(NAV_EXPAND_WIDTH)
        # The panel measures the shown window, so expand after the first layout.
        QTimer.singleShot(0, self, lambda: expand_navigation(self))
    else:
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        body = QHBoxLayout(central_widget)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        rail = navigation.FluentNavRail(central_widget)
        stack = QStackedWidget(central_widget)
        # Same surface as the Fluent shell: pages live on stackedWidget.
        self.stackedWidget = stack
        self.switchTo = _fallback_switch_to.__get__(self)
        stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.nav_shell = navigation.NavigationShell(rail, stack)
        _register_pages(self, fluent=False)
        body.addWidget(rail, 0)

        right = QWidget(central_widget)
        right_layout = QVBoxLayout(right)
        right_layout.setSpacing(tokens.SECTION_GAP)
        right_layout.setContentsMargins(
            tokens.PAGE_MARGIN, tokens.SPACE_MD, tokens.PAGE_MARGIN, tokens.PAGE_MARGIN
        )
        dashboard = self.create_dashboard()
        dashboard.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        right_layout.addWidget(dashboard, 0)
        right_layout.addWidget(stack, 1)
        body.addWidget(right, 1)

    self.create_statusbar()
    self.refresh_trade_action_buttons()
    self.refresh_table_empty_state()


def expand_navigation(self) -> None:
    """Show page labels when the window leaves enough room for the content."""
    if self.width() < NAV_LABEL_MIN_WINDOW_WIDTH:
        return
    self.navigationInterface.expand(useAni=False)


def _build_trading_page(self, view: QWidget) -> QWidget:
    """Trading page: dashboard + trading view + monitoring splitter.

    The ticket scrolls inside its own pane on short windows; chart, orders
    and holdings stay visible together from the minimum window size up.
    """
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(
        tokens.SPACE_MD, tokens.SPACE_XS, tokens.SPACE_MD, tokens.SPACE_XS
    )
    layout.setSpacing(tokens.SPACE_XS)

    dashboard = self.create_dashboard()
    dashboard.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    layout.addWidget(dashboard, 0)

    splitter = QSplitter(Qt.Orientation.Vertical)
    splitter.setChildrenCollapsible(False)

    view.setMinimumHeight(300)
    splitter.addWidget(view)
    splitter.addWidget(self.create_splitter())
    splitter.setHandleWidth(tokens.SPACE_XS)
    splitter.setStretchFactor(0, 2)
    splitter.setStretchFactor(1, 1)
    splitter.setSizes([460, 220])
    layout.addWidget(splitter, 1)
    return page


def _register_pages(self, shell=None, fluent: bool = False) -> None:
    """Register every legacy page (legacy order kept).

    ``fluent=True`` registers on the MSFluentWindow itself through
    ``addSubInterface`` (reference call shape); otherwise on the native
    fallback shell stored at ``self.nav_shell``.
    """
    try:
        from qfluentwidgets import FluentIcon as FIF
        from qfluentwidgets import NavigationItemPosition as FluentPosition
    except ImportError:
        FIF = None  # type: ignore[assignment]
        FluentPosition = None  # type: ignore[assignment]

    already: set[str] = set()
    if fluent:
        try:
            already = {
                self.stackedWidget.widget(i).objectName()
                for i in range(self.stackedWidget.count())
            }
        except Exception:
            already = set()
    for factory_name, label, icon_name, fif_name, position in TAB_DEFS:
        if factory_name in already:
            continue
        factory = getattr(self, factory_name, None)
        if not callable(factory):
            continue
        page = factory()
        if not isinstance(page, QWidget):
            continue
        if factory_name == "create_trading_view":
            page = _build_trading_page(self, page)
        else:
            page = navigation.wrap_scrollable(page)
        page.setObjectName(factory_name)
        if fluent and FIF is not None and FluentPosition is not None:
            fluent_pos = (
                FluentPosition.BOTTOM
                if position == NavigationItemPosition.BOTTOM
                else FluentPosition.TOP
            )
            # NOTE: the 4th positional arg is the selected icon in the
            # reference API, so position must stay a keyword argument.
            self.addSubInterface(page, getattr(FIF, fif_name), label, position=fluent_pos)
        else:
            target = shell if shell is not None else getattr(self, "nav_shell", None)
            if target is None:
                continue
            icon = _tab_icon(target.stack, icon_name)
            target.addSubInterface(page, icon, label, position, key=factory_name)


def _fallback_switch_to(self, widget) -> None:
    """Native-shell counterpart of ``FluentWindow.switchTo(widget)``."""
    stack = getattr(self, "stackedWidget", None)
    if stack is None:
        return
    try:
        stack.setCurrentWidget(widget)
    except Exception:
        pass


def create_navigation(self):
    """Build a standalone native nav-shell container (tests/diagnostics entry).

    Returns the ``(rail | page stack)`` widget and stores the controller
    on ``self.nav_shell``; the live window uses ``init_ui`` instead.
    """
    container, shell = navigation.create_shell()
    self.nav_shell = shell
    _register_pages(self, shell=shell, fluent=False)
    return container


def create_splitter(self):
    splitter = QSplitter(Qt.Orientation.Vertical)
    splitter.setChildrenCollapsible(False)

    table_stack = QStackedWidget()
    self.table = QTableWidget()
    setup_table(
        self.table,
        TABLE_COLUMNS,
        numeric=NUMERIC_COLUMNS,
        centered=CENTERED_COLUMNS,
        fit=set(range(ROW_BUTTON_COLUMNS[0])) - {FLEXIBLE_COLUMN},
    )
    header = self.table.horizontalHeader()
    for column in ROW_BUTTON_COLUMNS:
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(column, ROW_BUTTON_WIDTH)
    self.table.setAccessibleName("감시 및 보유 종목")
    self.table.setMinimumHeight(104)
    table_stack.addWidget(self.table)

    self.table_empty_state = EmptyState(
        "표시할 종목이 없습니다",
        "전략 설정에서 매매를 시작하면 감시 종목과 보유 현황이 표시됩니다.",
    )
    table_stack.addWidget(self.table_empty_state)
    table_stack.setCurrentWidget(self.table)
    self.table_stack = table_stack

    self.log_text = QTextEdit()
    self.log_text.setMinimumHeight(56)
    self.log_text.setAccessibleName("시스템 로그")
    self.log_text.setReadOnly(True)
    self.log_text.setPlaceholderText("로그가 여기에 표시됩니다...")
    document = self.log_text.document()
    if document is not None:
        document.setMaximumBlockCount(Config.MAX_LOG_LINES)

    splitter.addWidget(table_stack)
    splitter.addWidget(self.log_text)
    splitter.setStretchFactor(0, 3)
    splitter.setStretchFactor(1, 1)
    splitter.setSizes([150, 80])
    return splitter


def refresh_table_empty_state(self) -> None:
    """Toggle the holdings-table EmptyState overlay (safe to call anytime)."""
    stack = getattr(self, "table_stack", None)
    table = getattr(self, "table", None)
    empty = getattr(self, "table_empty_state", None)
    if stack is None or table is None or empty is None:
        return
    try:
        has_rows = table.rowCount() > 0
    except Exception:
        has_rows = True
    try:
        stack.setCurrentWidget(table if has_rows else empty)
    except Exception:
        pass


def table_state_label(self) -> QLabel | None:
    """Accessor for the empty-state title (tests/diagnostics)."""
    empty = getattr(self, "table_empty_state", None)
    if empty is None:
        return None
    return empty.title_label
