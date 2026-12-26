"""Semantic status badge (rules section 7).

The color comes from the global stylesheet through the ``statusKind``
dynamic property, so badges follow light/dark switches on their own.
"""

from __future__ import annotations

from PySide6.QtWidgets import QLabel


def repolish(widget) -> None:
    """Re-evaluate property selectors after a dynamic property changed."""
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


def set_status_badge(label: QLabel, kind: str) -> None:
    """Apply semantic coloring to an existing status ``QLabel`` in place."""
    if label.property("statusKind") == kind:
        return
    label.setProperty("statusKind", kind)
    repolish(label)


class StatusBadge(QLabel):
    """Small semantic status label: kind=success|warning|error|info|neutral."""

    def __init__(self, text: str = "", kind: str = "neutral", parent=None) -> None:
        super().__init__(text, parent)
        self.set_kind(kind)

    def set_kind(self, kind: str) -> None:
        set_status_badge(self, kind)

    def kind(self) -> str:
        return str(self.property("statusKind"))
