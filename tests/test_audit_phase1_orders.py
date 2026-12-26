"""ISSUE-001/002/003/008/009 회귀 테스트 (PROJECT_AUDIT.md Phase 1).

각 테스트는 수정된 동작을 고정한다. 수정 전 코드에서는 실패한다.
"""

import datetime
import os
import types
from typing import Any
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from upbit_autotrader.controllers.batch_controller import TraderBatchController
from upbit_autotrader.controllers.trading_controller import TraderTradingController
from upbit_autotrader.controllers.trading_parts.execution import validation as validation_mod
from upbit_autotrader.controllers.trading_parts.order_api import placement as placement_mod
from upbit_autotrader.controllers.ui_parts import order_ticket_ops, row_action_ops
from upbit_autotrader.services.order_service import UpbitOrderService

_APP = None


def _app():
    global _APP
    os.environ.setdefault("QT_QT_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication(["pytest-audit-phase1"])
    _APP = app
    return app


class _DummyLogger:
    def info(self, *args, **kwargs):
        return None

    def warning(self, *args, **kwargs):
        return None

    def error(self, *args, **kwargs):
        return None


class _FakeChanceUpbit:
    """orders/chance + 잔고 조회용 가짜 거래소."""

    def __init__(self, chance_map=None, balances=None):
        self.chance_map = chance_map or {}
        self.balances = balances or {}
        self.buy_calls = []
        self.sell_calls = []
        self.get_order_map = {}
        self.cancel_calls = []
        self.fail_first_buys = 0

    def _default_chance(self, ticker):
        return {
            "market": {
                "id": ticker,
                "state": "active",
                "bid_types": ["price", "limit"],
                "ask_types": ["market", "limit"],
                "bid": {"min_total": "5000"},
                "ask": {"min_total": "5000"},
            }
        }

    def get_chance(self, ticker):
        return self.chance_map.get(ticker, self._default_chance(ticker))

    def get_balance(self, currency="KRW"):
        return self.balances.get(currency, 0.0)

    def get_order(self, uuid):
        return self.get_order_map.get(uuid)

    def get_orders_by_uuids(self, uuids=None, identifiers=None):
        return []

    def buy_market_order(self, ticker, amount, identifier=None):
        self.buy_calls.append((ticker, amount, identifier))
        if self.fail_first_buys > 0:
            self.fail_first_buys -= 1
            raise TimeoutError("응답 유실(모의)")
        return {"uuid": f"buy-{len(self.buy_calls)}"}

    def sell_market_order(self, ticker, qty, identifier=None):
        self.sell_calls.append((ticker, qty, identifier))
        return {"uuid": f"sell-{len(self.sell_calls)}"}

    def cancel_order(self, uuid):
        self.cancel_calls.append(uuid)
        return {"uuid": uuid}


class _TicketHost(TraderTradingController):
    """티켓/퀵버튼 검증용 호스트. 모든 더블은 클래스 본문 메서드로 둔다."""

    def __init__(self, chance_map, balances=None, paper=False):
        self.upbit = _FakeChanceUpbit(chance_map, balances)
        self.is_connected = True
        self.order_service = UpbitOrderService()
        self.pending_orders = self.order_service.pending_orders
        self.logger = _DummyLogger()
        self.balance = 100000.0
        self._reserved_krw_by_ticker = {}
        self._active_session_id = 1
        self.universe = {}
        self.logs = []
        self.calls = []
        self.paper_flag = paper
        self.place_buy_result = (True, {"uuid": "ticket-buy-1"}, "")
        self.place_sell_result = (True, {"uuid": "ticket-sell-1"}, "")

    def _is_paper_mode(self):
        return bool(self.paper_flag)

    def _place_buy_order(self, ticker, krw_amount, session_id=0, source="order_ticket", identifier=""):
        self.calls.append((ticker, krw_amount))
        return self.place_buy_result

    def _place_sell_order(self, ticker, qty, side="SELL", session_id=0, source="order_ticket", identifier=""):
        self.calls.append((ticker, qty))
        return self.place_sell_result

    def log(self, msg="", *args, **kwargs):
        self.logs.append(str(msg))


def _ticket_holder(host, kind="시장가", amount=10000.0, price=0.0):
    _app()
    widget = order_ticket_ops.build_order_ticket(host)
    host.widget = widget
    host.chk_ticket_require_confirm.setChecked(False)
    host.combo_ticket_symbol.setCurrentText("KRW-BTC")
    host.combo_ticket_type.setCurrentText(kind)
    host.spin_ticket_price.setValue(price)
    host.spin_ticket_amount.setValue(amount)
    return host


# ---------------------------------------------------------------------------
# ISSUE-001: 티켓·행 퀵버튼 사전검증
# ---------------------------------------------------------------------------

def test_ticket_buy_blocked_when_market_suspended():
    host: Any = _TicketHost(
        {"KRW-BTC": {"market": {"id": "KRW-BTC", "state": "suspended",
                                "bid_types": ["price"], "ask_types": ["market"],
                                "bid": {"min_total": "5000"}}}}
    )
    _ticket_holder(host, kind="시장가", amount=10000.0)

    ok = order_ticket_ops.submit_ticket_order(host, "BUY")

    assert ok is False
    assert host.calls == []
    assert "주문 검증 실패" in host.lbl_ticket_status.text()


def test_ticket_sell_blocked_when_below_min_notional():
    host: Any = _TicketHost({})
    host.universe = {"KRW-BTC": {"current": 1000.0, "qty": 10.0}}
    _ticket_holder(host, kind="시장가", amount=2.0)

    ok = order_ticket_ops.submit_ticket_order(host, "SELL")

    assert ok is False
    assert host.calls == []
    assert "주문 검증 실패" in host.lbl_ticket_status.text()


def test_ticket_buy_passes_validation_then_places(monkeypatch):
    host: Any = _TicketHost({})
    _ticket_holder(host, kind="시장가", amount=10000.0)
    monkeypatch.setattr(order_ticket_ops, "_confirm_order", lambda *a: True)

    ok = order_ticket_ops.submit_ticket_order(host, "BUY")

    assert ok is True
    assert host.calls == [("KRW-BTC", 10000.0)]
    assert host.lbl_ticket_status.text() == "주문을 접수했습니다."


def test_row_quick_buy_blocked_by_chance():
    host: Any = _TicketHost(
        {"KRW-BTC": {"market": {"id": "KRW-BTC", "state": "halt",
                                "bid_types": ["price"], "ask_types": ["market"],
                                "bid": {"min_total": "5000"}}}}
    )
    host.spin_betting = None
    _ticket_holder(host, kind="시장가", amount=10000.0)
    host.balance = 100000.0

    ok = row_action_ops.row_quick_buy(host, "KRW-BTC")

    assert ok is False
    assert host.calls == []


# ---------------------------------------------------------------------------
# ISSUE-002: 방향별 pending 슬롯
# ---------------------------------------------------------------------------

class _DirectionTrader(TraderTradingController):
    def __init__(self, upbit):
        self.upbit = upbit
        self.is_connected = True
        self.order_service = UpbitOrderService()
        self.pending_orders = self.order_service.pending_orders
        self.logger = _DummyLogger()
        self.balance = 100000.0
        self._reserved_krw_by_ticker = {}
        self._active_session_id = 1
        self.universe = {}
        self.logs = []
        self.strategy = None

    def _is_paper_mode(self):
        return False

    def log(self, msg="", *args, **kwargs):
        self.logs.append(str(msg))

    def set_table_item(self, *args, **kwargs):
        return None

    def _update_statistics(self):
        return None


def test_sell_allowed_while_buy_pending_and_slots_are_independent():
    upbit = _FakeChanceUpbit()
    trader: Any = _DirectionTrader(upbit)
    trader.order_service.mark_pending("KRW-BTC", "BUY", "buy-uuid-1", identifier="buy-id-1")

    ok, result, err = placement_mod._place_sell_order(
        trader, "KRW-BTC", 1.0, side="SELL", session_id=1, source="test"
    )

    assert ok is True, err
    assert isinstance(result, dict)
    assert trader.order_service.has_pending("KRW-BTC", side="BUY")
    assert trader.order_service.has_pending("KRW-BTC", side="SELL")
    # uuid 스코프 정리: SELL만 지워지고 BUY는 남는다.
    assert trader.order_service.clear_pending_if_uuid("KRW-BTC", result["uuid"]) is True
    assert trader.order_service.has_pending("KRW-BTC", side="BUY")
    assert not trader.order_service.has_pending("KRW-BTC", side="SELL")
    # 엉뚱한 uuid로는 아무것도 지워지지 않는다.
    assert trader.order_service.clear_pending_if_uuid("KRW-BTC", "no-such-uuid") is False
    assert trader.order_service.has_pending("KRW-BTC", side="BUY")


def test_same_side_orders_still_blocked():
    upbit = _FakeChanceUpbit()
    trader: Any = _DirectionTrader(upbit)
    trader.order_service.mark_pending("KRW-BTC", "BUY", "buy-uuid-1")

    ok, _res, err = placement_mod._place_buy_order(trader, "KRW-BTC", 10000.0)
    assert ok is False
    assert "대기 중" in err
    assert upbit.buy_calls == []

    trader.order_service.mark_pending("KRW-ETH", "SELL", "sell-uuid-1")
    ok, _res, err = placement_mod._place_sell_order(trader, "KRW-ETH", 1.0, side="SELL")
    assert ok is False
    assert "대기 중" in err
    assert upbit.sell_calls == []


def test_reconcile_processes_both_direction_slots():
    upbit = _FakeChanceUpbit()
    upbit.get_order_map = {
        "buy-wait": {"state": "wait"},
        "sell-done": {"state": "done", "executed_volume": "1.0",
                      "executed_funds": "20000", "paid_fee": "10", "price": "20000"},
    }
    trader: Any = _DirectionTrader(upbit)
    trader._safe_get_order = lambda uuid: upbit.get_order(uuid)
    trader.universe = {"KRW-BTC": {"row": 0, "state": "매도주문중", "qty": 1.0,
                                   "invest_amt": 15000.0, "current": 20000.0,
                                   "buy_price": 15000.0, "ui_items": {}}}
    trader.total_realized_profit = 0.0
    trader.trade_count = 0
    trader.win_count = 0
    trader.lbl_total_profit = types.SimpleNamespace(setText=lambda *a: None)
    trader.get_account_holdings = lambda: []
    trader.add_trade_record = lambda *a, **k: None
    trader.get_balance = lambda: None
    trader.order_service.mark_pending("KRW-BTC", "BUY", "buy-wait")
    trader.order_service.mark_pending("KRW-BTC", "SELL", "sell-done")

    trader._reconcile_pending_orders(force=False)

    assert trader.order_service.has_pending("KRW-BTC", side="BUY")
    assert not trader.order_service.has_pending("KRW-BTC", side="SELL")


# ---------------------------------------------------------------------------
# ISSUE-003: 수동검토 해제 재조회-분기형
# ---------------------------------------------------------------------------

class _ReviewTable:
    def __init__(self):
        self.rows = []
        self.selected_row = 0

    def currentRow(self):
        return self.selected_row

    def setRowCount(self, count):
        self.rows = []

    def rowCount(self):
        return len(self.rows)

    def insertRow(self, row):
        self.rows.append([None] * 6)

    def setItem(self, row, col, item):
        self.rows[row][col] = item

    def item(self, row, col):
        return self.rows[row][col]


class _ReviewTrader(TraderTradingController):
    def __init__(self, upbit):
        self.upbit = upbit
        self.is_connected = True
        self.order_service = UpbitOrderService()
        self.pending_orders = self.order_service.pending_orders
        self.logger = _DummyLogger()
        self.balance = 100000.0
        self._reserved_krw_by_ticker = {"KRW-BTC": 6000.0}
        self._active_session_id = 1
        self.universe = {}
        self.logs = []
        self.strategy = None
        self._manual_review_queue = {}
        self._manual_review_row_keys = ["q-1"]
        self.manual_review_table = _ReviewTable()
        self.table = types.SimpleNamespace(
            setItem=lambda *a: None, item=lambda *a: None)
        self.lbl_manual_review_count = types.SimpleNamespace(setText=lambda *a: None)

    def log(self, msg="", *args, **kwargs):
        self.logs.append(str(msg))

    def set_table_item(self, *args, **kwargs):
        return None

    def add_trade_record(self, *args, **kwargs):
        return None

    def get_balance(self, currency="KRW"):
        return None

    def _update_statistics(self):
        return None


def _queue_review(trader, uuid, side="BUY"):
    trader.order_service.mark_pending("KRW-BTC", side, uuid, reserved_krw=6000.0)
    trader.order_service.transition_pending("KRW-BTC", "wait", reason="test")
    trader.order_service.transition_pending("KRW-BTC", "timeout", reason="test")
    trader.order_service.transition_pending("KRW-BTC", "manual_review", reason="test")
    pending = dict(trader.order_service.get_pending("KRW-BTC", side=side) or {})
    trader._manual_review_queue["q-1"] = {
        "ticker": "KRW-BTC",
        "uuid": uuid,
        "reason": "test",
        "queued_at": datetime.datetime.now().isoformat(),
        "pending": pending,
    }


def _review_universe():
    return {"KRW-BTC": {"row": 0, "state": "주문중", "qty": 0, "invest_amt": 0,
                        "current": 50000000.0, "buy_price": 0.0,
                        "high_since_buy": 0.0, "max_profit_rate": 0.0,
                        "partial_sold": [], "ui_items": {}}}


def test_resolve_done_order_clears_pending():
    _app()
    upbit = _FakeChanceUpbit()
    upbit.get_order_map = {
        "buy-done": {"state": "done", "executed_volume": "0.01", "paid_fee": "100",
                     "trades": [{"price": "50000000", "volume": "0.01"}]},
    }
    trader: Any = _ReviewTrader(upbit)
    trader.universe = _review_universe()
    _queue_review(trader, "buy-done", side="BUY")
    with patch("upbit_autotrader.controllers.trading_controller.QTimer.singleShot",
               side_effect=lambda *_: None):
        trader.resolve_selected_manual_review()

    assert trader._manual_review_queue == {}
    assert not trader.order_service.has_pending("KRW-BTC")
    assert trader.universe["KRW-BTC"]["qty"] > 0


def test_resolve_wait_order_keeps_pending_with_warning():
    _app()
    upbit = _FakeChanceUpbit()
    upbit.get_order_map = {"buy-wait": {"state": "wait"}}
    trader: Any = _ReviewTrader(upbit)
    _queue_review(trader, "buy-wait", side="BUY")

    trader.resolve_selected_manual_review()

    assert trader._manual_review_queue == {}
    assert trader.order_service.has_pending("KRW-BTC")
    assert any("pending 유지" in msg for msg in trader.logs)


def test_cancel_and_resolve_clears_pending_and_releases_reserved():
    _app()
    upbit = _FakeChanceUpbit()
    upbit.get_order_map = {"buy-wait": {"state": "cancel"}}
    trader: Any = _ReviewTrader(upbit)
    trader.universe = _review_universe()
    _queue_review(trader, "buy-wait", side="BUY")
    with patch("upbit_autotrader.controllers.trading_controller.QTimer.singleShot",
               side_effect=lambda *_: None):
        trader.cancel_and_resolve_selected_manual_review()

    assert upbit.cancel_calls == ["buy-wait"]
    assert trader._manual_review_queue == {}
    assert not trader.order_service.has_pending("KRW-BTC")
    assert trader._reserved_krw_by_ticker.get("KRW-BTC", 0.0) == 0.0


# ---------------------------------------------------------------------------
# ISSUE-008: 예약금 덮어쓰기 방지 + 주문 직전 잔고 재조회
# ---------------------------------------------------------------------------

class _ReserveHost(TraderTradingController):
    def __init__(self, upbit, balance):
        self.upbit = upbit
        self.is_connected = True
        self.order_service = UpbitOrderService()
        self.logger = _DummyLogger()
        self.balance = balance
        self._reserved_krw_by_ticker = {}
        self._balance_last_refresh_ts = 0.0
        self._rate_limit_state = None

    def _is_paper_mode(self):
        return False

    def log(self, msg="", *args, **kwargs):
        return None

    def _mark_reconciliation_dirty(self):
        return None


def test_second_reserve_same_ticker_rejected_and_first_kept():
    host: Any = _ReserveHost(None, 20000.0)

    assert host._reserve_krw_for_buy("KRW-BTC", 6000.0) is True
    assert host._reserve_krw_for_buy("KRW-BTC", 5000.0) is False
    assert host._reserved_krw_by_ticker["KRW-BTC"] == 6000.0


def test_reserve_refreshes_stale_cached_balance_before_order():
    upbit = _FakeChanceUpbit(balances={"KRW": 5000.0})
    host: Any = _ReserveHost(upbit, 20000.0)

    assert host._reserve_krw_for_buy("KRW-BTC", 6000.0) is False
    assert host.balance == 5000.0


# ---------------------------------------------------------------------------
# ISSUE-009: 확인-우선 주문 생성 + 폴백 retry 래퍼 통일
# ---------------------------------------------------------------------------

def test_confirm_first_recovers_lost_response_without_duplicate():
    host: Any = _DirectionTrader(_FakeChanceUpbit())
    upbit = host.upbit
    upbit.fail_first_buys = 1
    recovered = {"uuid": "recovered-uuid", "state": "wait"}
    host._api_get_orders_by_uuids = lambda uuids=None, identifiers=None: [recovered]

    result = placement_mod._api_buy_market_order(host, "KRW-BTC", 10000.0, identifier="buy-id-1")

    assert isinstance(result, dict)
    assert result["uuid"] == "recovered-uuid"
    assert len(upbit.buy_calls) == 1  # 재발행 없음


def test_confirm_first_reissues_once_with_same_identifier_when_missing():
    host: Any = _DirectionTrader(_FakeChanceUpbit())
    upbit = host.upbit
    upbit.fail_first_buys = 1

    result = placement_mod._api_buy_market_order(host, "KRW-BTC", 10000.0, identifier="buy-id-9")

    assert isinstance(result, dict)
    assert result["uuid"] == "buy-2"
    assert len(upbit.buy_calls) == 2
    assert [call[2] for call in upbit.buy_calls] == ["buy-id-9", "buy-id-9"]


def test_confirm_first_paper_mode_calls_once_without_lookup():
    host: Any = _DirectionTrader(_FakeChanceUpbit())
    attempts = []

    def _attempt():
        attempts.append(1)
        return {"uuid": "paper-1"}

    with patch.object(type(host), "_is_paper_mode", lambda self: True):
        result = placement_mod._create_order_confirm_first(host, _attempt, "paper-id-1")

    assert result["uuid"] == "paper-1"
    assert len(attempts) == 1


def test_batch_fallback_uses_identifier_and_confirm_first():
    upbit = _FakeChanceUpbit()
    upbit.fail_first_buys = 1

    class _BatchHost(TraderBatchController):
        def __init__(self):
            self.upbit = upbit
            self.order_service = UpbitOrderService()
            self.logger = _DummyLogger()
            self.logs = []
            self._active_session_id = 3

        def log(self, msg):
            self.logs.append(str(msg))

        def _api_get_orders_by_uuids(self, uuids=None, identifiers=None):
            return [{"uuid": "batch-recovered", "state": "wait"}]

    from upbit_autotrader.controllers.batch_parts import batch_ops

    trader: Any = _BatchHost()

    ok, result, err = batch_ops._fallback_place_market_order(
        trader, "buy", "KRW-BTC", 10000.0, side="BUY", session_id=3, source="batch_buy",
        reserved_krw=10000.0,
    )

    assert ok is True, err
    assert isinstance(result, dict)
    assert result["uuid"] == "batch-recovered"
    assert len(upbit.buy_calls) == 1
    pending = trader.order_service.get_pending("KRW-BTC", side="BUY")
    assert pending is not None
    assert pending["identifier"]
