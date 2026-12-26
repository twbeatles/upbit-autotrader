"""Shared table setup: alignment, density, and an empty-state overlay."""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QHeaderView, QStyledItemDelegate, QTableWidget

from upbit_autotrader.ui.components.empty_state import EmptyState

ROW_HEIGHT = 32


class ColumnAlignDelegate(QStyledItemDelegate):
    """Right-align numeric columns and center status columns."""

    def __init__(
        self, parent=None, numeric: Iterable[int] = (), centered: Iterable[int] = ()
    ) -> None:
        super().__init__(parent)
        self._numeric = frozenset(numeric)
        self._centered = frozenset(centered)

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        if index.column() in self._numeric:
            option.displayAlignment = (
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        elif index.column() in self._centered:
            option.displayAlignment = Qt.AlignmentFlag.AlignCenter


class TableEmptyOverlay(EmptyState):
    """Placeholder over a table viewport, visible only while it has no rows."""

    def __init__(self, table: QTableWidget, title: str, hint: str = "") -> None:
        super().__init__(title, hint, parent=table.viewport())
        self._table = table
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        table.viewport().installEventFilter(self)
        model = table.model()
        model.rowsInserted.connect(self.sync)
        model.rowsRemoved.connect(self.sync)
        model.modelReset.connect(self.sync)
        self.sync()

    def sync(self, *_args) -> None:
        self.setGeometry(self._table.viewport().rect())
        self.setVisible(self._table.rowCount() == 0)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize:
            self.setGeometry(self._table.viewport().rect())
        return False


def setup_table(
    table: QTableWidget,
    headers: list[str],
    *,
    numeric: Iterable[int] = (),
    centered: Iterable[int] = (),
    row_height: int = ROW_HEIGHT,
    fit: Iterable[int] = (),
) -> None:
    """Apply the read-only table contract used by every page.

    ``fit`` columns are as wide as their content, so prices are never cut off;
    the remaining columns share what is left.
    """
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels(headers)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    for column in fit:
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
    header.setHighlightSections(False)
    alignments = {
        **dict.fromkeys(range(len(headers)), Qt.AlignmentFlag.AlignLeft),
        **dict.fromkeys(numeric, Qt.AlignmentFlag.AlignRight),
        **dict.fromkeys(centered, Qt.AlignmentFlag.AlignHCenter),
    }
    for column, alignment in alignments.items():
        header_item = table.horizontalHeaderItem(column)
        if header_item is not None:
            header_item.setTextAlignment(alignment | Qt.AlignmentFlag.AlignVCenter)
    vertical = table.verticalHeader()
    vertical.setVisible(False)
    vertical.setMinimumSectionSize(row_height)
    vertical.setDefaultSectionSize(row_height)
    table.setShowGrid(False)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setItemDelegate(ColumnAlignDelegate(table, numeric, centered))
