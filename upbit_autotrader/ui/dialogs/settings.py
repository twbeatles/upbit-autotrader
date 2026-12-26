"""Primary dialog implementations for UI flows."""

from __future__ import annotations

from typing import Any, Dict

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
)

from upbit_autotrader.ui import design_tokens as tokens


class SettingsDialog(QDialog):
    """System settings dialog."""

    def __init__(self, parent=None, settings: Dict[str, Any] | None = None):
        super().__init__(parent)
        self.settings = dict(settings or {})
        self.init_ui()

    def init_ui(self) -> None:
        self.setWindowTitle("시스템 설정")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setSpacing(tokens.SPACE_SM)

        group_tray = QGroupBox("트레이")
        tray_layout = QVBoxLayout()
        self.chk_minimize_to_tray = QCheckBox("창을 닫으면 트레이로 최소화")
        self.chk_minimize_to_tray.setChecked(bool(self.settings.get("minimize_to_tray", True)))
        tray_layout.addWidget(self.chk_minimize_to_tray)

        self.chk_show_tray_notifications = QCheckBox("트레이 알림 표시")
        self.chk_show_tray_notifications.setChecked(bool(self.settings.get("show_tray_notifications", True)))
        tray_layout.addWidget(self.chk_show_tray_notifications)
        group_tray.setLayout(tray_layout)
        layout.addWidget(group_tray)

        group_startup = QGroupBox("시작")
        startup_layout = QVBoxLayout()
        self.chk_run_at_startup = QCheckBox("Windows 시작 시 자동 실행")
        self.chk_run_at_startup.setChecked(bool(self.settings.get("run_at_startup", False)))
        startup_layout.addWidget(self.chk_run_at_startup)

        self.chk_start_minimized = QCheckBox("최소화 상태로 시작")
        self.chk_start_minimized.setChecked(bool(self.settings.get("start_minimized", False)))
        startup_layout.addWidget(self.chk_start_minimized)

        self.chk_auto_connect = QCheckBox("시작할 때 API 자동 접속")
        self.chk_auto_connect.setChecked(bool(self.settings.get("auto_connect", False)))
        startup_layout.addWidget(self.chk_auto_connect)

        group_startup.setLayout(startup_layout)
        layout.addWidget(group_startup)

        group_misc = QGroupBox("소리")
        misc_layout = QVBoxLayout()
        self.chk_sound_enabled = QCheckBox("소리 알림 사용")
        self.chk_sound_enabled.setChecked(bool(self.settings.get("sound_enabled", True)))
        misc_layout.addWidget(self.chk_sound_enabled)
        group_misc.setLayout(misc_layout)
        layout.addWidget(group_misc)

        layout.addStretch(1)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch(1)

        btn_save = QPushButton("저장")
        btn_save.setProperty("primary", True)
        btn_save.setDefault(True)
        btn_save.clicked.connect(self.accept)
        btn_layout.addWidget(btn_save)

        btn_cancel = QPushButton("취소")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(btn_cancel)

        layout.addLayout(btn_layout)

    def get_settings(self) -> Dict[str, Any]:
        return {
            "minimize_to_tray": self.chk_minimize_to_tray.isChecked(),
            "show_tray_notifications": self.chk_show_tray_notifications.isChecked(),
            "run_at_startup": self.chk_run_at_startup.isChecked(),
            "start_minimized": self.chk_start_minimized.isChecked(),
            "auto_connect": self.chk_auto_connect.isChecked(),
            "sound_enabled": self.chk_sound_enabled.isChecked(),
        }
