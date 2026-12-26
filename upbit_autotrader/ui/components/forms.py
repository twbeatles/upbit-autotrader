"""Form helpers: aligned grids, label associations, and wheel protection."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QGridLayout,
    QLabel,
    QLineEdit,
    QWidget,
)

from upbit_autotrader.ui import design_tokens as tokens

FORM_LABEL_WIDTH = 112
FORM_FIELD_MIN_WIDTH = 88


class _WheelGuard(QObject):
    """Let the page scroll instead of editing the value under the cursor."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if (
            event.type() == QEvent.Type.Wheel
            and isinstance(watched, QWidget)
            and not watched.hasFocus()
        ):
            event.ignore()
            return True
        return False


def setup_fields(page: QWidget) -> None:
    """Prepare a page's spin boxes and combo boxes.

    Unfocused fields ignore the wheel, and spin box text gets the same inset
    as the other inputs (Qt drops the QSS padding of the embedded editor).
    """
    guard = _WheelGuard(page)
    for kind in (QAbstractSpinBox, QComboBox):
        for field in page.findChildren(kind):
            field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            field.installEventFilter(guard)
    for spin in page.findChildren(QAbstractSpinBox):
        spin.lineEdit().setTextMargins(tokens.SPACE_XS, 0, 0, 0)


def _is_field(widget: QWidget | None) -> bool:
    return isinstance(widget, (QAbstractSpinBox, QComboBox, QLineEdit))


def align_form_grid(grid: QGridLayout) -> None:
    """Give label/field column pairs equal widths and link labels to fields."""
    grid.setHorizontalSpacing(tokens.SPACE_SM)
    grid.setVerticalSpacing(tokens.SPACE_XS)
    for col in range(0, max(grid.columnCount(), 6), 2):
        grid.setColumnMinimumWidth(col, FORM_LABEL_WIDTH)
        grid.setColumnMinimumWidth(col + 1, FORM_FIELD_MIN_WIDTH)
        grid.setColumnStretch(col, 0)
        grid.setColumnStretch(col + 1, 1)
    link_labels(grid)


def link_labels(grid: QGridLayout) -> None:
    """Use the preceding label as buddy and accessible name of each field."""
    for row in range(grid.rowCount()):
        for col in range(grid.columnCount() - 1):
            item = grid.itemAtPosition(row, col)
            following = grid.itemAtPosition(row, col + 1)
            if item is None or following is None:
                continue
            label, field = item.widget(), following.widget()
            if isinstance(label, QLabel) and field is not None and _is_field(field):
                label.setBuddy(field)
                field.setAccessibleName(label.text().rstrip(":"))
