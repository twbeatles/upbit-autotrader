from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from upbit_autotrader.core.config import Config
from upbit_autotrader.ui import design_tokens as tokens
from upbit_autotrader.ui.components.forms import align_form_grid, setup_fields


def _percent_spin(minimum: float, maximum: float, value: float, tooltip: str) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setValue(value)
    spin.setSuffix(" %")
    spin.setToolTip(tooltip)
    return spin


def _refresh_after_coin_edit(self) -> None:
    """Show newly typed coins on the trading page (skip plain focus changes)."""
    if not self.input_coins.isModified():
        return
    self.input_coins.setModified(False)
    self.refresh_trading_view()


def _build_watch_group(self) -> QGroupBox:
    group = QGroupBox("감시 종목과 진입")
    grid = QGridLayout(group)

    grid.addWidget(QLabel("감시 코인"), 0, 0)
    self.input_coins = QLineEdit(Config.DEFAULT_COINS)
    self.input_coins.setPlaceholderText("예: KRW-BTC,KRW-ETH,KRW-XRP")
    self.input_coins.setToolTip(Config.TOOLTIPS["coins"])
    self.input_coins.editingFinished.connect(lambda: _refresh_after_coin_edit(self))
    grid.addWidget(self.input_coins, 0, 1, 1, 5)

    grid.addWidget(QLabel("캔들 간격"), 1, 0)
    self.combo_candle = QComboBox()
    self.combo_candle.addItems(list(Config.CANDLE_INTERVALS.keys()))
    self.combo_candle.setCurrentText(Config.DEFAULT_CANDLE)
    self.combo_candle.setToolTip(Config.TOOLTIPS["candle"])
    grid.addWidget(self.combo_candle, 1, 1)

    grid.addWidget(QLabel("종목당 투자비중"), 1, 2)
    self.spin_betting = _percent_spin(
        1, 100, Config.DEFAULT_BETTING_RATIO, Config.TOOLTIPS["betting"]
    )
    grid.addWidget(self.spin_betting, 1, 3)

    grid.addWidget(QLabel("변동성 K값"), 1, 4)
    self.spin_k = QDoubleSpinBox()
    self.spin_k.setRange(0.1, 1.0)
    self.spin_k.setSingleStep(0.1)
    self.spin_k.setValue(Config.DEFAULT_K_VALUE)
    self.spin_k.setToolTip(Config.TOOLTIPS["k_value"])
    grid.addWidget(self.spin_k, 1, 5)
    align_form_grid(grid)
    return group


def _build_exit_group(self) -> QGroupBox:
    group = QGroupBox("청산")
    grid = QGridLayout(group)
    grid.addWidget(QLabel("트레일링 발동"), 0, 0)
    self.spin_ts_start = _percent_spin(
        0.5, 30.0, Config.DEFAULT_TS_START, Config.TOOLTIPS["ts_start"]
    )
    grid.addWidget(self.spin_ts_start, 0, 1)

    grid.addWidget(QLabel("트레일링 하락폭"), 0, 2)
    self.spin_ts_stop = _percent_spin(
        0.5, 15.0, Config.DEFAULT_TS_STOP, Config.TOOLTIPS["ts_stop"]
    )
    grid.addWidget(self.spin_ts_stop, 0, 3)

    grid.addWidget(QLabel("절대 손절률"), 0, 4)
    self.spin_loss = _percent_spin(
        0.5, 20.0, Config.DEFAULT_LOSS_CUT, Config.TOOLTIPS["loss_cut"]
    )
    grid.addWidget(self.spin_loss, 0, 5)
    align_form_grid(grid)
    return group


def _build_run_group(self) -> QGroupBox:
    group = QGroupBox("자동매매")
    layout = QVBoxLayout(group)
    layout.setSpacing(tokens.SPACE_XS)
    hint = QLabel("API에 접속하거나, 고급 설정에서 페이퍼 트레이딩을 켜면 시작할 수 있습니다.")
    hint.setProperty("role", "secondary")
    hint.setWordWrap(True)
    layout.addWidget(hint)

    row = QHBoxLayout()
    row.setSpacing(tokens.SPACE_XS)
    self.btn_start = QPushButton("전략 분석 및 매매 시작")
    self.btn_start.setObjectName("startBtn")
    self.btn_start.setProperty("primary", True)
    self.btn_start.setMinimumSize(200, tokens.CONTROL_HEIGHT_LG)
    self.btn_start.clicked.connect(self.start_trading)
    self.btn_start.setEnabled(False)

    self.btn_stop = QPushButton("매매 중지")
    self.btn_stop.setObjectName("stopBtn")
    self.btn_stop.setMinimumSize(120, tokens.CONTROL_HEIGHT_LG)
    self.btn_stop.clicked.connect(self.stop_trading)
    self.btn_stop.setEnabled(False)

    self.btn_save = QPushButton("설정 저장")
    self.btn_save.setMinimumHeight(tokens.CONTROL_HEIGHT_LG)
    self.btn_save.setToolTip("전략 설정과 고급 설정을 함께 저장합니다. (Ctrl+S)")
    self.btn_save.clicked.connect(lambda: self.save_settings_with_feedback())

    row.addWidget(self.btn_start)
    row.addWidget(self.btn_stop)
    row.addStretch(1)
    row.addWidget(self.btn_save)
    layout.addLayout(row)
    return group


def _build_batch_group(self) -> QGroupBox:
    group = QGroupBox("일괄 주문")
    row = QHBoxLayout(group)
    row.setSpacing(tokens.SPACE_XS)

    self.btn_batch_buy = QPushButton("일괄 매수")
    self.btn_batch_buy.setMinimumSize(120, tokens.CONTROL_HEIGHT_MD)
    self.btn_batch_buy.setToolTip("입력된 코인들을 현재 시장가로 균등 분배 매수합니다.")
    self.btn_batch_buy.clicked.connect(self.execute_batch_buy)
    self.btn_batch_buy.setEnabled(False)

    self.btn_batch_sell = QPushButton("일괄 매도")
    self.btn_batch_sell.setMinimumSize(120, tokens.CONTROL_HEIGHT_MD)
    self.btn_batch_sell.setProperty("destructive", True)
    self.btn_batch_sell.setToolTip("현재 보유 중인 모든 코인을 시장가로 일괄 매도합니다.")
    self.btn_batch_sell.clicked.connect(self.execute_batch_sell)
    self.btn_batch_sell.setEnabled(False)

    self.chk_auto_start_after_batch = QCheckBox("완료 후 자동매매 시작")
    self.chk_auto_start_after_batch.setToolTip(
        "일괄 매도/매수 완료 후 자동으로 알고리즘 매매를 시작합니다."
    )
    row.addWidget(self.btn_batch_buy)
    row.addWidget(self.btn_batch_sell)
    row.addWidget(self.chk_auto_start_after_batch)
    row.addStretch(1)
    return group


def create_strategy_tab(self):
    """Strategy page. The order ticket lives on the trading page only."""
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setSpacing(tokens.SPACE_MD)
    layout.setContentsMargins(
        tokens.PAGE_MARGIN, tokens.SPACE_MD, tokens.PAGE_MARGIN, tokens.SPACE_MD
    )
    layout.addWidget(_build_watch_group(self))
    layout.addWidget(_build_exit_group(self))
    layout.addWidget(_build_run_group(self))
    layout.addWidget(_build_batch_group(self))
    layout.addStretch(1)
    setup_fields(widget)
    return widget
