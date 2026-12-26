from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QPushButton, QVBoxLayout, QWidget

from upbit_autotrader.controllers.ui_parts.advanced_tab import (
    alert_group,
    execution_group,
    filter_groups,
    legacy_advanced_groups,
    market_regime_group,
    meta_group,
    paper_group,
    preset_group,
    risk_groups,
    sizing_group,
    strategy_engine_group,
)
from upbit_autotrader.controllers.ui_parts.ops_tab import (
    build_ops_tab as build_ops_tab,  # facade: ui_controller + tests consume via this namespace
)
from upbit_autotrader.ui import design_tokens as tokens
from upbit_autotrader.ui.components.forms import align_form_grid, setup_fields
from upbit_autotrader.ui.components.section_header import SectionHeader


def _advanced_sections(self):
    """(title, description, groups) in the order users set things up."""
    # Empty when the strategy module is unavailable.
    legacy = legacy_advanced_groups.build_legacy_advanced_groups(self)
    return (
        ("시작하기", "프리셋으로 기본값을 채우고, 페이퍼 모드로 먼저 검증하세요.", [
            preset_group.build_preset_group(self),
            paper_group.build_paper_group(self),
        ]),
        ("진입 조건", "조건을 모두 통과한 종목만 매수합니다.", [
            filter_groups.build_rsi_group(self),
            filter_groups.build_macd_group(self),
            filter_groups.build_volume_group(self),
            market_regime_group.build_market_regime_group(self),
            meta_group.build_meta_group(self),
        ]),
        ("리스크와 비중", "손실 한도와 종목당 투자금을 정합니다.", [
            risk_groups.build_risk_group(self),
            sizing_group.build_sizing_group(self),
            *legacy[:1],
        ]),
        ("전략과 실행", "신호를 만드는 전략과 주문을 내는 방식입니다.", [
            strategy_engine_group.build_strategy_engine_group(self),
            execution_group.build_execution_group(self),
            *legacy[1:2],
        ]),
        ("알림과 긴급 조치", "", [
            alert_group.build_alert_group(self),
            *legacy[2:],
        ]),
    )


def build_advanced_tab(self):
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setSpacing(tokens.SPACE_SM)
    layout.setContentsMargins(
        tokens.PAGE_MARGIN, tokens.SPACE_MD, tokens.PAGE_MARGIN, tokens.SPACE_MD
    )
    for index, (title, description, groups) in enumerate(_advanced_sections(self)):
        if index:
            layout.addSpacing(tokens.SPACE_SM)
        layout.addWidget(SectionHeader(title, description))
        for group in groups:
            grid = group.layout()
            if isinstance(grid, QGridLayout):
                align_form_grid(grid)
            layout.addWidget(group)

    btn_save = QPushButton("설정 저장")
    btn_save.setProperty("primary", True)
    btn_save.setMinimumSize(120, tokens.CONTROL_HEIGHT_MD)
    btn_save.setToolTip("전략 설정과 고급 설정을 함께 저장합니다. (Ctrl+S)")
    btn_save.clicked.connect(lambda: self.save_settings_with_feedback())
    layout.addWidget(btn_save, 0, Qt.AlignmentFlag.AlignRight)
    layout.addStretch(1)
    setup_fields(widget)
    return widget
