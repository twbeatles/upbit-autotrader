from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from upbit_autotrader.ui import design_tokens as tokens
from upbit_autotrader.ui.components.tables import TableEmptyOverlay, setup_table

MANUAL_REVIEW_COLUMNS = ["등록 시각", "경과", "종목", "주문 UUID", "사유", "주문 상태"]


def _confirm_resolve(self) -> None:
    """Resolving drops the order from tracking, so ask before a selected row goes."""
    if self.manual_review_table.currentRow() >= 0:
        reply = QMessageBox.question(
            self,
            "수동검토 해제",
            "선택한 주문을 거래소에서 재조회한 뒤 대기열에서 제거할까요?\n체결 확인되면 pending도 함께 정리되고, 미확인이면 pending은 유지됩니다.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
    self.resolve_selected_manual_review()


def _confirm_cancel_and_resolve(self) -> None:
    """Cancelling sends a real cancel to the exchange, so confirm explicitly."""
    if self.manual_review_table.currentRow() < 0:
        if hasattr(self, "cancel_and_resolve_selected_manual_review"):
            self.cancel_and_resolve_selected_manual_review()
        return
    reply = QMessageBox.question(
        self,
        "취소 후 해제",
        "선택한 주문을 거래소에서 취소한 뒤 대기열에서 제거할까요?\n미체결 주문이 실제로 취소됩니다.",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    if reply != QMessageBox.StandardButton.Yes:
        return
    if hasattr(self, "cancel_and_resolve_selected_manual_review"):
        self.cancel_and_resolve_selected_manual_review()


def build_ops_tab(self):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setSpacing(tokens.SPACE_SM)
    layout.setContentsMargins(
        tokens.PAGE_MARGIN, tokens.SPACE_MD, tokens.PAGE_MARGIN, tokens.SPACE_MD
    )

    top_row = QHBoxLayout()
    self.lbl_manual_review_count = QLabel("수동검토 큐 0건")
    self.lbl_manual_review_count.setProperty("role", "title")
    top_row.addWidget(self.lbl_manual_review_count)
    top_row.addStretch(1)

    self.btn_manual_review_refresh = QPushButton("새로고침")
    self.btn_manual_review_refresh.setToolTip("대기열을 다시 읽습니다.")
    self.btn_manual_review_refresh.clicked.connect(self.refresh_manual_review_table)
    top_row.addWidget(self.btn_manual_review_refresh)

    self.btn_manual_review_requery = QPushButton("재조회")
    self.btn_manual_review_requery.setToolTip("선택한 주문의 체결 여부를 거래소에서 다시 확인합니다.")
    self.btn_manual_review_requery.clicked.connect(self.requery_selected_manual_review)
    top_row.addWidget(self.btn_manual_review_requery)

    self.btn_manual_review_resolve = QPushButton("해제")
    self.btn_manual_review_resolve.setToolTip("거래소 재조회 후 대기열에서 제거합니다. 체결 확인되면 pending도 정리되고, 미확인이면 pending은 유지됩니다.")
    self.btn_manual_review_resolve.clicked.connect(lambda: _confirm_resolve(self))
    top_row.addWidget(self.btn_manual_review_resolve)

    self.btn_manual_review_cancel_resolve = QPushButton("취소 후 해제")
    self.btn_manual_review_cancel_resolve.setToolTip("거래소에 주문 취소를 요청한 뒤 대기열에서 제거하고 pending을 정리합니다.")
    self.btn_manual_review_cancel_resolve.clicked.connect(lambda: _confirm_cancel_and_resolve(self))
    top_row.addWidget(self.btn_manual_review_cancel_resolve)
    layout.addLayout(top_row)

    self.manual_review_table = QTableWidget()
    setup_table(self.manual_review_table, MANUAL_REVIEW_COLUMNS, numeric=(1,))
    self.manual_review_table.setAccessibleName("수동검토 대기 주문")
    TableEmptyOverlay(
        self.manual_review_table,
        "검토할 주문이 없습니다",
        "체결 여부를 확인하지 못한 주문이 생기면 여기에 표시됩니다.",
    )
    layout.addWidget(self.manual_review_table)

    if hasattr(self, "refresh_manual_review_table"):
        self.refresh_manual_review_table()
    return widget
