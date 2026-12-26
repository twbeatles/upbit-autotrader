"""Primary dialog implementations for UI flows."""

from __future__ import annotations

from typing import Any, Dict, Iterable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from upbit_autotrader.ui import design_tokens as tokens
from upbit_autotrader.ui.components.status_badge import set_status_badge
from upbit_autotrader.ui.formatting import format_quantity
from upbit_autotrader.ui.theme import trade_color


class EmergencyCloseDialog(QDialog):
    """Confirm emergency close-all operation."""

    def __init__(self, parent=None, holdings: Iterable[Dict[str, Any]] | None = None):
        super().__init__(parent)
        self.holdings = list(holdings or [])
        self.init_ui()

    def init_ui(self) -> None:
        self.setWindowTitle("전량 긴급 청산")
        self.setMinimumSize(440, 360)
        self.resize(520, 420)

        layout = QVBoxLayout(self)
        layout.setSpacing(tokens.SPACE_SM)

        warning = QLabel("모든 보유 코인을 시장가로 즉시 매도합니다. 취소할 수 없습니다.")
        set_status_badge(warning, "error")
        warning.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(warning)

        group = QGroupBox(f"보유 종목 {len(self.holdings)}개")
        group_layout = QVBoxLayout()
        list_widget = QListWidget()

        if self.holdings:
            for h in self.holdings:
                ticker = str(h.get("ticker", ""))
                qty = float(h.get("qty", 0.0) or 0.0)
                pnl = float(h.get("pnl", 0.0) or 0.0)
                value = float(h.get("value", 0.0) or 0.0)
                item = QListWidgetItem(f"{ticker}  {format_quantity(qty)}개  {value:,.0f}원  {pnl:+.2f}%")
                item.setForeground(trade_color("up" if pnl >= 0 else "down"))
                list_widget.addItem(item)
        else:
            list_widget.addItem("보유 종목이 없습니다")

        group_layout.addWidget(list_widget)
        group.setLayout(group_layout)
        layout.addWidget(group)

        self.chk_confirm = QCheckBox("위험을 이해했으며 전량 매도를 실행합니다")
        layout.addWidget(self.chk_confirm)

        btn_layout = QHBoxLayout()
        btn_cancel = QPushButton("취소")
        btn_cancel.setDefault(True)
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(btn_cancel)

        btn_layout.addStretch(1)

        self.btn_confirm = QPushButton("전량 매도")
        self.btn_confirm.setProperty("destructive", True)
        self.btn_confirm.setEnabled(False)
        self.btn_confirm.clicked.connect(self.accept)
        btn_layout.addWidget(self.btn_confirm)

        layout.addLayout(btn_layout)

        self.chk_confirm.stateChanged.connect(
            lambda _state: self.btn_confirm.setEnabled(self.chk_confirm.isChecked())
        )
