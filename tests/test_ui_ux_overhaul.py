"""Regression tests for specs/001-ui-ux-overhaul (finding ids in comments)."""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from upbit_autotrader.controllers.ui_parts import (
    order_ticket_ops,
    preset_ops,
    trading_view_ops,
)
from upbit_autotrader.ui import design_tokens as tokens
from upbit_autotrader.ui import theme
from upbit_autotrader.ui.components.forms import setup_fields
from upbit_autotrader.ui.components.tables import TableEmptyOverlay, setup_table
from upbit_autotrader.ui.formatting import (
    format_price,
    format_quantity,
    format_regime_status,
    strip_emoji,
)


@pytest.fixture(scope="module")
def app() -> Any:
    return QApplication.instance() or QApplication(["pytest-ui-ux"])


def _ticket(paper: bool = True, **extra: Any) -> Any:
    holder = SimpleNamespace(balance=100000.0, calls=[], paper=paper, **extra)
    holder._is_paper_mode = lambda: holder.paper

    def place(side):
        def _place(ticker, amount, source="", **_kwargs):
            holder.calls.append((side, ticker, amount))
            return True, {}, ""

        return _place

    holder._place_buy_order = place("BUY")
    holder._place_sell_order = place("SELL")
    holder._place_best_buy_order = place("BEST_BUY")
    holder._place_best_sell_order = place("BEST_SELL")
    holder.root = order_ticket_ops.build_order_ticket(holder)
    return holder


# ------------------------------------------------------------------ shell


@pytest.fixture(scope="module")
def trader(app, tmp_path_factory):
    pytest.importorskip("qfluentwidgets")
    from upbit_autotrader.app.trader import UpbitProTrader

    previous = os.getcwd()
    os.chdir(tmp_path_factory.mktemp("trader"))
    with pytest.MonkeyPatch.context() as patch:
        # The empty folder looks like a first run, which opens a modal question.
        patch.setattr(UpbitProTrader, "check_first_run", lambda _self: None)
        window = UpbitProTrader()
    yield window
    window.tray_icon.hide()
    window.deleteLater()
    os.chdir(previous)


def test_visible_ticket_is_the_one_orders_read(trader):  # F1
    trading_page = trader.stackedWidget.widget(0)
    for name in ("spin_ticket_amount", "combo_ticket_symbol", "lbl_ticket_mode", "btn_ticket_buy"):
        assert trading_page.isAncestorOf(getattr(trader, name)), name


def test_commands_are_reachable_without_a_menu_bar(trader):  # F3
    if hasattr(trader, "menuBar"):
        pytest.skip("native fallback shell")
    for key in ("command_tools", "command_settings", "command_help"):
        assert trader.navigationInterface.widget(key) is not None
    labels = [action.text() for action in trader._tools_menu.actions()]
    assert labels == ["백테스트 실행", "거래 분석 리포트", "거래 내역 내보내기", "로그 폴더 열기"]


def test_paper_toggle_updates_ticket_badge(trader):  # F4
    trader.chk_paper_trading.setChecked(True)
    assert trader.lbl_ticket_mode.text() == "PAPER"
    trader.chk_paper_trading.setChecked(False)
    assert trader.lbl_ticket_mode.text() == "LIVE"


def test_log_drops_emoji(trader):  # F19
    trader.log("✅ 설정 저장")
    assert trader.log_text.toPlainText().endswith("] 설정 저장")


def test_start_button_stays_locked_while_running():  # F16
    class _Button:
        enabled = None

        def setEnabled(self, value):
            self.enabled = value

    host = SimpleNamespace(
        is_connected=True, upbit=object(), is_running=True,
        btn_start=_Button(), btn_batch_buy=_Button(), btn_batch_sell=_Button(),
    )
    preset_ops.refresh_trade_action_buttons(host)
    assert host.btn_start.enabled is False
    assert host.btn_batch_sell.enabled is True


@pytest.mark.parametrize(("saved", "kind"), [(True, "success"), (False, "error")])
def test_save_reports_its_outcome(saved, kind):  # F14
    shown = []
    host = SimpleNamespace(
        save_settings=lambda: saved,
        notify_success=lambda *_a: shown.append("success"),
        notify_error=lambda *_a: shown.append("error"),
    )
    preset_ops.save_settings_with_feedback(host)
    assert shown == [kind]


# ----------------------------------------------------------------- ticket


def test_ticket_keeps_eight_decimals(app):  # F2
    holder = _ticket()
    holder.spin_ticket_amount.setValue(0.00123456)
    assert holder.spin_ticket_amount.value() == pytest.approx(0.00123456, abs=1e-12)
    assert holder.spin_ticket_amount.text() == "0.00123456"


def test_ticket_order_carries_exact_quantity(app):  # F2
    holder = _ticket()
    holder.chk_ticket_require_confirm.setChecked(False)
    holder.combo_ticket_symbol.setCurrentText("KRW-BTC")
    holder.spin_ticket_amount.setValue(0.00123456)
    assert order_ticket_ops.submit_ticket_order(holder, "SELL") is True
    assert holder.calls == [("SELL", "KRW-BTC", pytest.approx(0.00123456, abs=1e-12))]


def test_limit_kind_disables_order_buttons(app):
    holder = _ticket()
    holder.combo_ticket_type.setCurrentText("지정가")
    assert not holder.btn_ticket_buy.isEnabled()
    assert not holder.btn_ticket_sell.isEnabled()
    holder.combo_ticket_type.setCurrentText("시장가")
    assert holder.btn_ticket_buy.isEnabled()


def test_confirm_message_names_mode_side_and_unit():  # F9
    buy = order_ticket_ops._confirm_message("KRW-BTC", "BUY", "시장가", 10000, False)
    assert "LIVE" in buy and "매수" in buy and "10,000 원" in buy
    sell = order_ticket_ops._confirm_message("KRW-BTC", "SELL", "시장가", 0.0012, True)
    assert "PAPER" in sell and "매도" in sell and "0.0012 BTC" in sell


def test_declined_confirmation_sends_nothing(app, monkeypatch):  # F9
    holder = _ticket(paper=False)
    holder.spin_ticket_amount.setValue(10000)
    monkeypatch.setattr(order_ticket_ops, "_confirm_order", lambda *_a: False)
    assert order_ticket_ops.submit_ticket_order(holder, "BUY") is False
    assert holder.calls == []


def test_best_order_dry_run_matches_exchange_payload(app):  # F17
    sent = []

    class _Client:
        def test_order(self, **kwargs):
            sent.append(kwargs)
            return {}

    holder = _ticket(upbit=_Client())
    holder.combo_ticket_symbol.setCurrentText("KRW-BTC")
    holder.combo_ticket_type.setCurrentText("최유리")
    holder.spin_ticket_amount.setValue(10000)
    order_ticket_ops.ticket_dry_run(holder)
    by_side = {item["side"]: item for item in sent}
    assert (by_side["bid"]["price"], by_side["bid"]["volume"]) == (10000, None)
    assert (by_side["ask"]["price"], by_side["ask"]["volume"]) == (None, 10000)
    assert {item["time_in_force"] for item in sent} == {"ioc"}


# ------------------------------------------------------------ market data


def test_orderbook_shows_levels_next_to_the_spread(app):  # F5
    units = [
        {"ask_price": 1001 + i, "ask_size": 1, "bid_price": 1000 - i, "bid_size": 1}
        for i in range(15)
    ]
    host = SimpleNamespace(
        upbit=SimpleNamespace(get_orderbook=lambda *_a, **_k: [{"orderbook_units": units}]),
        universe={}, balance=0.0, _is_paper_mode=lambda: True,
    )
    host.root = trading_view_ops.build_trading_view(host)
    trading_view_ops.select_trading_symbol(host, "KRW-BTC")
    table: Any = host.table_trading_orderbook
    prices = [table.item(row, 0).text() for row in range(table.rowCount())]
    assert prices == [
        "1,005", "1,004", "1,003", "1,002", "1,001",
        "1,000", "999.0", "998.0", "997.0", "996.0",
    ]


@pytest.mark.parametrize(
    ("value", "text"),
    [(143250000, "143,250,000"), (231.5, "231.5"), (3.12, "3.120"), (0.01234, "0.01234"),
     (0, "-"), (None, "-"), ("x", "-")],
)
def test_format_price_keeps_low_priced_coins_readable(value, text):  # F6
    assert format_price(value) == text


def test_other_formatters():
    assert format_quantity(0.1) == "0.1"
    assert format_quantity(1000) == "1,000"
    assert format_regime_status("neutral", 50.0) == "시장 레짐: 중립 50.0"
    assert strip_emoji("⚠️ [KRW-BTC] 확인") == "[KRW-BTC] 확인"


# ----------------------------------------------------- accessibility, theme


def _luminance(color: str) -> float:
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("dark", [False, True])
def test_text_colors_meet_wcag_aa(dark):
    palette = tokens.palette(dark)
    texts = {
        **{key: palette[key] for key in ("text_primary", "text_secondary", "accent_text")},
        **{kind: tokens.status_color(kind, dark) for kind in ("success", "warning", "error", "info")},
        **tokens.trade_text_colors(dark),
    }
    failures = [
        f"{name} on {surface}: {_contrast(color, palette[surface]):.2f}"
        for name, color in texts.items()
        for surface in ("background", "surface", "surface_alt")
        if _contrast(color, palette[surface]) < 4.5
    ]
    assert not failures, failures


def test_button_text_meets_wcag_aa():
    for color in (tokens.ACCENT, tokens.TRADE_BUY, tokens.TRADE_SELL):
        assert _contrast("#ffffff", color) >= 4.5, color


def test_unchanged_theme_is_not_reapplied(app, monkeypatch):
    theme.apply_theme(app)
    applied = []
    monkeypatch.setattr(theme, "apply_theme", lambda *_a, **_k: applied.append(1))
    theme.sync_system_theme()
    assert applied == []


def test_wheel_does_not_edit_unfocused_fields(app):  # F13
    page = QWidget()
    spin = QSpinBox()
    spin.setValue(5)
    QVBoxLayout(page).addWidget(spin)
    setup_fields(page)
    event = QWheelEvent(
        QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase, False,
    )
    assert event.type() == QEvent.Type.Wheel
    QApplication.sendEvent(spin, event)
    assert spin.value() == 5


def test_empty_overlay_follows_row_count(app):  # F21
    table = QTableWidget()
    setup_table(table, ["가격"], numeric=(0,))
    overlay = TableEmptyOverlay(table, "비어 있음")
    assert not overlay.isHidden()
    table.insertRow(0)
    table.setItem(0, 0, QTableWidgetItem("1"))
    assert overlay.isHidden()
    table.setRowCount(0)
    assert not overlay.isHidden()
