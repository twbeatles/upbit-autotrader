"""Primary dialog implementations for UI flows."""

from __future__ import annotations

from typing import List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
)

from upbit_autotrader.core.config import Config


class HelpDialog(QDialog):
    """Simple tabbed help dialog using Config.HELP_CONTENT markdown text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()

    def init_ui(self) -> None:
        self.setWindowTitle("도움말")
        self.setMinimumSize(480, 400)
        self.resize(720, 600)

        layout = QVBoxLayout(self)
        tabs = QTabWidget()

        help_content = getattr(Config, "HELP_CONTENT", {}) or {}

        quick = QTextEdit()
        quick.setReadOnly(True)
        quick.setHtml(self.markdown_to_html(str(help_content.get("quick_start", "빠른 시작 안내가 없습니다."))))
        tabs.addTab(quick, "빠른 시작")

        strategy = QTextEdit()
        strategy.setReadOnly(True)
        strategy.setHtml(self.markdown_to_html(str(help_content.get("strategy", "전략 안내가 없습니다."))))
        tabs.addTab(strategy, "전략")

        faq = QTextEdit()
        faq.setReadOnly(True)
        faq.setHtml(self.markdown_to_html(str(help_content.get("faq", "자주 묻는 질문이 없습니다."))))
        tabs.addTab(faq, "자주 묻는 질문")

        layout.addWidget(tabs)

        btn_close = QPushButton("닫기")
        btn_close.clicked.connect(self.close)
        layout.addWidget(btn_close, 0, Qt.AlignmentFlag.AlignRight)

    @staticmethod
    def markdown_to_html(text: str) -> str:
        lines = text.splitlines()
        html_lines: List[str] = ["<div style='line-height:1.6'>"]

        for line in lines:
            s = line.strip()
            if not s:
                html_lines.append("<br>")
                continue
            if s.startswith("### "):
                html_lines.append(f"<h3>{s[4:]}</h3>")
                continue
            if s.startswith("## "):
                html_lines.append(f"<h2>{s[3:]}</h2>")
                continue
            if s.startswith("# "):
                html_lines.append(f"<h1>{s[2:]}</h1>")
                continue
            if s.startswith("- ") or s.startswith("* "):
                html_lines.append(f"<li>{s[2:]}</li>")
                continue
            html_lines.append(f"<p>{s}</p>")

        html_lines.append("</div>")
        return "".join(html_lines)
