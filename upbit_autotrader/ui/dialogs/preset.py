"""Primary dialog implementations for UI flows."""

from __future__ import annotations

import datetime
import json
import os
import re
from typing import Any, Dict

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
)

from upbit_autotrader.core.config import Config
from upbit_autotrader.ui import design_tokens as tokens
from upbit_autotrader.ui.components.infobar import notify_or_fallback
from upbit_autotrader.ui.components.status_badge import set_status_badge


class PresetManagerDialog(QDialog):
    """Manage strategy presets."""

    def __init__(self, parent=None, current_values: Dict[str, Any] | None = None):
        super().__init__(parent)
        self.current_values = current_values or {}
        self.presets = self.load_presets()
        self.selected_preset = None
        self.init_ui()

    def init_ui(self) -> None:
        self.setWindowTitle("프리셋 관리")
        self.setMinimumSize(480, 480)
        self.resize(640, 620)

        layout = QVBoxLayout(self)
        layout.setSpacing(tokens.SPACE_SM)

        group_list = QGroupBox("저장된 프리셋")
        list_layout = QHBoxLayout()

        self.preset_list = QListWidget()
        self.preset_list.setAccessibleName("저장된 프리셋")
        self.preset_list.currentItemChanged.connect(
            lambda current, _previous: current and self.on_preset_selected(current)
        )
        self.preset_list.itemDoubleClicked.connect(lambda _item: self.apply_preset())
        list_layout.addWidget(self.preset_list, 2)

        self.detail_label = QLabel("프리셋을 선택하면 상세 값이 표시됩니다.")
        self.detail_label.setWordWrap(True)
        self.detail_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        detail_scroll = QScrollArea()
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        detail_scroll.setWidget(self.detail_label)
        list_layout.addWidget(detail_scroll, 3)

        group_list.setLayout(list_layout)
        layout.addWidget(group_list)

        group_new = QGroupBox("현재 설정을 프리셋으로 저장")
        new_layout = QHBoxLayout()
        new_layout.addWidget(QLabel("이름"))

        self.input_name = QLineEdit()
        self.input_name.setPlaceholderText("예: 야간 단타")
        new_layout.addWidget(self.input_name)

        btn_save = QPushButton("저장")
        btn_save.setDefault(True)
        btn_save.clicked.connect(self.save_current_preset)
        new_layout.addWidget(btn_save)

        group_new.setLayout(new_layout)
        layout.addWidget(group_new)

        self.lbl_feedback = QLabel()
        self.lbl_feedback.setWordWrap(True)
        self.lbl_feedback.hide()
        layout.addWidget(self.lbl_feedback)

        btn_layout = QHBoxLayout()
        btn_delete = QPushButton("삭제")
        btn_delete.setProperty("destructive", True)
        btn_delete.setAutoDefault(False)
        btn_delete.clicked.connect(self.delete_preset)
        btn_layout.addWidget(btn_delete)

        btn_layout.addStretch(1)

        btn_apply = QPushButton("적용")
        btn_apply.setProperty("primary", True)
        btn_apply.setAutoDefault(False)
        btn_apply.clicked.connect(self.apply_preset)
        btn_layout.addWidget(btn_apply)

        btn_close = QPushButton("닫기")
        btn_close.setAutoDefault(False)
        btn_close.clicked.connect(self.close)
        btn_layout.addWidget(btn_close)

        layout.addLayout(btn_layout)
        self.refresh_preset_list()

    def load_presets(self) -> Dict[str, Dict[str, Any]]:
        presets = dict(Config.DEFAULT_PRESETS)
        if not os.path.exists(Config.PRESETS_FILE):
            return presets

        try:
            with open(Config.PRESETS_FILE, "r", encoding="utf-8") as f:
                user_presets = json.load(f)
            if isinstance(user_presets, dict):
                presets.update(user_presets)
        except Exception:
            pass
        return presets

    def save_presets_to_file(self) -> None:
        from upbit_autotrader.services.atomic_file import write_json_atomic

        user_presets = {k: v for k, v in self.presets.items() if k not in Config.DEFAULT_PRESETS}
        write_json_atomic(Config.PRESETS_FILE, user_presets)

    def refresh_preset_list(self) -> None:
        self.preset_list.clear()
        for key, preset in self.presets.items():
            name = str(preset.get("name", key))
            is_default = key in Config.DEFAULT_PRESETS
            prefix = "[기본] " if is_default else "[사용자] "
            item = QListWidgetItem(prefix + name)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.preset_list.addItem(item)

    def on_preset_selected(self, item: QListWidgetItem) -> None:
        key = item.data(Qt.ItemDataRole.UserRole)
        preset = self.presets.get(key, {})
        lines = [
            f"<b>{preset.get('name', key)}</b>",
            "",
            str(preset.get("description", "설명 없음")),
            "",
            "<b>매매 기준</b>",
            f"변동성 K값: {preset.get('k', '-')}",
            f"트레일링 발동: {preset.get('ts_start', '-')}%",
            f"트레일링 하락폭: {preset.get('ts_stop', '-')}%",
            f"절대 손절률: {preset.get('loss', '-')}%",
            f"종목당 투자비중: {preset.get('betting', '-')}%",
            f"RSI 상한선: {preset.get('rsi_upper', '-')}",
            f"최대 보유 종목: {preset.get('max_holdings', '-')}",
            "",
            "<b>전략 엔진</b>",
            f"전략 엔진: {'사용' if preset.get('use_strategy_engine') else '사용 안 함'}",
            f"실행 모드: {preset.get('strategy_mode', '-')}",
            f"단일 전략: {preset.get('single_strategy', '-')}",
            f"진입 게이트 정책: {preset.get('engine_gate_policy', '-')}",
            f"앙상블 임계점수: {preset.get('ensemble_threshold', '-')}",
            "",
            "<b>페이퍼 트레이딩</b>",
            f"페이퍼 모드: {'사용' if preset.get('paper_trading') else '사용 안 함'}",
        ]
        self.detail_label.setText("<br>".join(lines))

    def _feedback(self, kind: str, title: str, message: str, modal_fallback) -> None:
        """Inline feedback: a banner on the parent would sit behind this dialog."""
        self.lbl_feedback.setText(message)
        set_status_badge(self.lbl_feedback, kind)
        self.lbl_feedback.show()
        if self.parent() is None:
            notify_or_fallback(self, kind, title, message, fallback=modal_fallback)

    @staticmethod
    def _preset_content_equal(stored: Dict[str, Any], current_values: Dict[str, Any]) -> bool:
        """이름·설명 메타를 제외하고 실제 설정값만 비교한다."""
        body = {k: v for k, v in stored.items() if k not in ("name", "description")}
        return bool(body) and body == dict(current_values or {})

    def _unique_preset_key(self, name: str) -> str:
        """대소문자·공백이 다른 이름의 충돌 시 덮어쓰지 않고 숫자 접미사를 붙인다."""
        base_key = "custom_" + re.sub(r"\s+", "_", name.lower())[:48]
        key = base_key
        suffix = 2
        while key in self.presets and not self._preset_content_equal(self.presets[key], self.current_values):
            key = f"{base_key}_{suffix}"
            suffix += 1
        return key

    def save_current_preset(self) -> None:
        name = self.input_name.text().strip()
        if not name:
            self._feedback(
                "warning", "알림", "프리셋 이름을 입력하세요.",
                modal_fallback=lambda: QMessageBox.warning(self, "알림", "프리셋 이름을 입력하세요."),
            )
            return

        key = self._unique_preset_key(name)
        if key in Config.DEFAULT_PRESETS:
            self._feedback(
                "warning", "알림", "기본 프리셋과 겹치는 이름입니다. 다른 이름을 입력하세요.",
                modal_fallback=lambda: QMessageBox.warning(self, "알림", "기본 프리셋과 겹치는 이름입니다. 다른 이름을 입력하세요."),
            )
            return

        self.presets[key] = {
            "name": name,
            "description": f"{datetime.datetime.now().strftime('%Y-%m-%d')}에 저장한 사용자 프리셋",
            **self.current_values,
        }
        self.save_presets_to_file()
        self.refresh_preset_list()
        self.input_name.clear()
        self._feedback(
            "success", "저장 완료", f"'{name}' 프리셋을 저장했습니다.",
            modal_fallback=lambda: QMessageBox.information(self, "저장 완료", f"'{name}' 프리셋을 저장했습니다."),
        )

    def delete_preset(self) -> None:
        item = self.preset_list.currentItem()
        if not item:
            return

        key = item.data(Qt.ItemDataRole.UserRole)
        if key in Config.DEFAULT_PRESETS:
            self._feedback(
                "warning", "알림", "기본 프리셋은 삭제할 수 없습니다.",
                modal_fallback=lambda: QMessageBox.warning(self, "알림", "기본 프리셋은 삭제할 수 없습니다."),
            )
            return

        name = self.presets.get(key, {}).get("name", key)
        reply = QMessageBox.question(
            self,
            "프리셋 삭제",
            f"'{name}' 프리셋을 삭제할까요?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.presets.pop(key, None)
        self.save_presets_to_file()
        self.refresh_preset_list()
        self.detail_label.setText("프리셋을 선택하면 상세 값이 표시됩니다.")

    def apply_preset(self) -> None:
        item = self.preset_list.currentItem()
        if not item:
            self._feedback(
                "warning", "알림", "적용할 프리셋을 선택하세요.",
                modal_fallback=lambda: QMessageBox.warning(self, "알림", "적용할 프리셋을 선택하세요."),
            )
            return

        key = item.data(Qt.ItemDataRole.UserRole)
        self.selected_preset = self.presets.get(key)
        self.accept()

    def get_selected_preset(self):
        return self.selected_preset
