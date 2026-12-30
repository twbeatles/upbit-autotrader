"""ISSUE-001~008 후속 조치 및 매도 TWAP 회귀 테스트."""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from upbit_autotrader.controllers.trading_parts import lifecycle_ops
from upbit_autotrader.controllers.trading_parts.execution import twap as twap_mod
from upbit_autotrader.controllers.trading_parts.execution.buy_flow import (
    check_buy_execution,
)
from upbit_autotrader.controllers.trading_parts.execution.validation import (
    _validate_live_order_request,
)
from upbit_autotrader.controllers.trading_parts.order_api.placement import (
    _recover_uncertain_order,
)
from upbit_autotrader.execution.reconciliation_store import ReconciliationStore
from upbit_autotrader.services.order_service import UpbitOrderService


def _app():
    os.environ.setdefault("QT_QT_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication(["pytest-audit-followup"])
    return app


class _DummyLogger:
    def info(self, *args, **kwargs):
        return None

    def warning(self, *args, **kwargs):
        return None

    def error(self, *args, **kwargs):
        return None

    def debug(self, *args, **kwargs):
        return None


def _chance(ask_min=5000.0, bid_min=5000.0, state="active"):
    return {
        "market": {
            "id": "KRW-BTC",
            "state": state,
            "bid_types": ["price", "limit"],
            "ask_types": ["market", "limit"],
            "bid": {"min_total": bid_min},
            "ask": {"min_total": ask_min},
        }
    }


# ISSUE-001 -----------------------------------------------------------------


def test_sell_uses_ask_side_min_total():
    host = SimpleNamespace(
        _is_paper_mode=lambda: False,
        _api_get_order_chance=lambda ticker: _chance(ask_min=8000.0),
    )
    ok, err, _c = _validate_live_order_request(host, "KRW-BTC", "SELL", qty=0.00007, ref_price=100_000_000.0)
    assert ok is False
    assert "최소 주문금액" in err
    ok2, _e2, _c2 = _validate_live_order_request(host, "KRW-BTC", "SELL", qty=0.00009, ref_price=100_000_000.0)
    assert ok2 is True


def test_sell_blocked_when_price_unknown():
    host = SimpleNamespace(
        _is_paper_mode=lambda: False,
        _api_get_order_chance=lambda ticker: _chance(),
    )
    ok, err, _c = _validate_live_order_request(host, "KRW-BTC", "SELL", qty=0.01, ref_price=0.0)
    assert ok is False
    assert "확인할 수 없어" in err


def test_sell_btc_market_without_min_total_passes():
    host = SimpleNamespace(
        _is_paper_mode=lambda: False,
        _api_get_order_chance=lambda ticker: {"market": {"id": "BTC-ETH", "state": "active"}},
    )
    ok, _err, _c = _validate_live_order_request(host, "BTC-ETH", "SELL", qty=0.5, ref_price=0.0)
    assert ok is True


# ISSUE-002 -----------------------------------------------------------------


def _uncertain_host(upbit, paper=False):
    host = SimpleNamespace(
        upbit=upbit,
        order_service=UpbitOrderService(),
        _manual_review_queue={},
        _active_session_id=1,
        logger=_DummyLogger(),
        logs=[],
    )
    host.pending_orders = host.order_service.pending_orders
    host._is_paper_mode = lambda: paper
    host._ensure_order_stability_state = lambda: None
    host._transition_pending = lambda *a, **k: None
    host._mark_reconciliation_dirty = lambda *a, **k: None
    host._register_manual_review = lambda ticker, uuid, reason="", order=None, extra=None: host._manual_review_queue.__setitem__(
        uuid or ticker, {"ticker": ticker, "reason": reason, "order": order, "extra": extra or {}}
    )
    host.log = lambda msg="", *a, **k: host.logs.append(str(msg))
    return host


def test_recover_uncertain_order_found_keeps_pending():
    host = _uncertain_host(SimpleNamespace())
    host._api_get_orders_by_uuids = lambda identifiers=None, uuids=None: [
        {"uuid": "real-uuid", "state": "wait"}
    ]
    assert _recover_uncertain_order(host, "KRW-BTC", side="SELL", identifier="sell-1") is True
    pending = host.order_service.get_pending("KRW-BTC", side="SELL")
    assert pending is not None and pending.get("uuid") == "real-uuid"
    assert host._manual_review_queue == {}


def test_recover_uncertain_order_missing_registers_manual_review():
    host = _uncertain_host(SimpleNamespace())
    host._api_get_orders_by_uuids = lambda identifiers=None, uuids=None: []
    assert _recover_uncertain_order(host, "KRW-BTC", side="SELL", identifier="sell-9", reason="boom") is False
    assert host.order_service.get_pending("KRW-BTC") is None
    assert host._manual_review_queue != {}
    entry = next(iter(host._manual_review_queue.values()))
    assert entry["extra"]["identifier"] == "sell-9"


def test_recover_uncertain_order_paper_keeps_legacy_path():
    host = _uncertain_host(SimpleNamespace(), paper=True)
    assert _recover_uncertain_order(host, "KRW-BTC", side="BUY", identifier="buy-1") is False
    assert host._manual_review_queue == {}
    assert host.order_service.get_pending("KRW-BTC") is None


# ISSUE-003 -----------------------------------------------------------------


def _persist_host(tmp_path, persist_on):
    from upbit_autotrader.controllers.trading_parts import lifecycle_ops as ops

    store = ReconciliationStore(str(tmp_path / "reconciliation_state.json"))
    host = SimpleNamespace(
        order_service=UpbitOrderService(),
        reconciliation_store=store,
        persist_reconciliation_state=persist_on,
        _manual_review_queue={},
        _orphan_events=[],
        _reserved_krw_by_ticker={},
        _twap_buy_plans={},
        _twap_sell_plans={},
        _active_session_id=7,
        _reconciliation_dirty=True,
        logger=_DummyLogger(),
    )
    host.pending_orders = host.order_service.pending_orders
    for name in (
        "_ensure_order_stability_state",
        "_mark_reconciliation_dirty",
        "_build_reconciliation_state",
        "_persist_reconciliation_state",
        "_load_reconciliation_state",
    ):
        setattr(host, name, getattr(ops, name).__get__(host))
    return host


def test_off_force_save_keeps_full_snapshot(tmp_path):
    host = _persist_host(tmp_path, persist_on=False)
    host.order_service.mark_pending("KRW-BTC", "BUY", "uuid-1")
    host._manual_review_queue["KRW-BTC"] = {"ticker": "KRW-BTC", "reason": "r"}
    host._twap_sell_plans["KRW-BTC"] = {
        "quantities": [0.01],
        "next_idx": 0,
        "interval_sec": 8,
        "session_id": 7,
        "curr_price": 100.0,
        "skipped_slices": 0,
        "skipped_notional_krw": 0.0,
    }
    assert host._persist_reconciliation_state(force=True) is True
    saved = json.loads((tmp_path / "reconciliation_state.json").read_text(encoding="utf-8"))
    assert "uuid-1" in json.dumps(saved, ensure_ascii=False)
    assert saved["manual_review_queue"] != {}
    assert saved["twap_sell_plans"]["KRW-BTC"]["quantities"] == [0.01]


def test_off_load_restores_review_and_sell_plans(tmp_path):
    writer = _persist_host(tmp_path, persist_on=False)
    writer.order_service.mark_pending("KRW-BTC", "BUY", "uuid-2")
    writer._manual_review_queue["KRW-BTC"] = {"ticker": "KRW-BTC", "reason": "r"}
    writer._twap_sell_plans["KRW-BTC"] = {
        "quantities": [0.02],
        "next_idx": 0,
        "interval_sec": 8,
        "session_id": 7,
        "curr_price": 100.0,
        "skipped_slices": 0,
        "skipped_notional_krw": 0.0,
    }
    assert writer._persist_reconciliation_state(force=True) is True

    reader = _persist_host(tmp_path, persist_on=False)
    reader._load_reconciliation_state()
    assert reader.order_service.get_pending("KRW-BTC") is not None
    assert reader._manual_review_queue != {}
    assert reader._twap_sell_plans["KRW-BTC"]["quantities"] == [0.02]


# ISSUE-004 -----------------------------------------------------------------


def test_session_mismatch_triggers_immediate_reconcile():
    calls = []
    host = SimpleNamespace(
        order_service=UpbitOrderService(),
        _active_session_id=5,
        logger=_DummyLogger(),
        logs=[],
    )
    host.order_service.mark_pending("KRW-BTC", "BUY", "uuid-s", session_id=1, source="auto_buy")
    host._ensure_order_stability_state = lambda: None
    host._handle_session_mismatch_terminal = lambda **k: calls.append(("terminal", k))
    host._reconcile_pending_orders = lambda force=False: calls.append(("reconcile", force))
    host._safe_get_order = lambda uuid: {"uuid": uuid, "state": "wait"}
    host.log = lambda *a, **k: None
    check_buy_execution(host, "KRW-BTC", "uuid-s", retry_count=0, session_id=1)
    assert ("reconcile", False) in calls
    assert not [c for c in calls if c[0] == "terminal"]


# ISSUE-007 -----------------------------------------------------------------


def test_reserve_retries_once_after_cache_invalidation():
    from upbit_autotrader.controllers.trading_parts import account_ops

    balances = iter([5_000.0, 20_000.0])
    host = SimpleNamespace(
        balance=0.0,
        _balance_last_refresh_ts=0.0,
        _reserved_krw_by_ticker={},
        order_service=UpbitOrderService(),
        logger=_DummyLogger(),
        logs=[],
    )
    host._ensure_order_stability_state = lambda: None
    host._mark_reconciliation_dirty = lambda *a, **k: None
    host._is_paper_mode = lambda: False
    host._api_get_balance = lambda currency: next(balances)
    host.log = lambda *a, **k: None
    assert account_ops._reserve_krw_for_buy(host, "KRW-BTC", 10_000.0) is True
    assert host._reserved_krw_by_ticker.get("KRW-BTC", 0.0) == 10_000.0


# ISSUE-008 -----------------------------------------------------------------


def test_discord_stats_reports_failures(monkeypatch):
    from upbit_autotrader.notifications import notifiers

    monkeypatch.setattr(notifiers, "requests", None)
    from upbit_autotrader.notifications.notifiers import DiscordNotifier

    bot = DiscordNotifier("http://x")
    assert bot.enabled is True
    stats = bot.stats()
    assert stats["failed_count"] == 0 and stats["queued"] == 0
    bot.stop()


def test_telegram_queue_bounded_and_reported():
    from upbit_autotrader.notifications.notifiers import TelegramNotifier

    bot = TelegramNotifier("token", "chat")
    for i in range(TelegramNotifier.MAX_QUEUE + 50):
        bot.send(f"m{i}")
    stats = bot.stats()
    assert stats["queued"] <= TelegramNotifier.MAX_QUEUE
    assert stats["dropped_count"] >= 50
    bot.stop()
    assert bot.stats()["enabled"] is True


# 매도 TWAP ------------------------------------------------------------------


def _sell_host(chance):
    from upbit_autotrader.services.order_service import UpbitOrderService as Svc

    host = SimpleNamespace(
        chance=chance,
        order_service=Svc(),
        universe={"KRW-BTC": {"row": 0, "current": 100_000.0, "buy_price": 90_000.0, "qty": 1.0, "state": "보유중"}},
        _twap_sell_plans={},
        _twap_buy_plans={},
        logs=[],
        place_calls=[],
        logger=_DummyLogger(),
    )
    host.pending_orders = host.order_service.pending_orders
    host._ensure_order_stability_state = lambda: None
    host._get_spin_value = lambda _n, default: default
    host._is_paper_mode = lambda: False
    host._api_get_order_chance = lambda _t: host.chance
    host._resolve_market_regime_fields = lambda **k: {}
    host._mark_reconciliation_dirty = lambda *a, **k: None
    host.set_table_item = lambda *a, **k: None
    host.log = lambda msg="", *a, **k: host.logs.append(str(msg))

    def _place_sell_order(ticker, qty, side="SELL", session_id=0, source=""):
        host.place_calls.append((ticker, float(qty), side, source))
        result = {"uuid": f"sell-{len(host.place_calls)}"}
        host.order_service.mark_pending(ticker, side, result["uuid"], session_id=session_id, source=source)
        return True, result, ""

    host._place_sell_order = _place_sell_order
    host.check_sell_execution = lambda *a, **k: None
    return host


_ACTIVE_CHANCE = {
    "market": {
        "id": "KRW-BTC",
        "state": "active",
        "bid_types": ["price", "limit"],
        "ask_types": ["market", "limit"],
        "bid": {"min_total": "5000"},
        "ask": {"min_total": "5000"},
    }
}


def test_split_sell_quantities_proportional():
    from upbit_autotrader.controllers.trading_parts.execution.twap import (
        _split_sell_quantities,
    )

    out = _split_sell_quantities(1.0, [6000.0, 4000.0], 100.0)
    assert len(out) == 2
    assert abs(sum(out) - 1.0) < 1e-9
    assert abs(out[0] - 0.6) < 1e-9


def test_start_twap_sell_places_first_slice_and_skips_dust(monkeypatch):
    _app()
    fired = []
    monkeypatch.setattr(QTimer, "singleShot", staticmethod(lambda *args: fired.append(args)))
    host = _sell_host(_ACTIVE_CHANCE)
    ok = twap_mod._start_twap_sell(
        host,
        ticker="KRW-BTC",
        curr_price=100_000.0,
        qty_total=1.0,
        slices=[60_000_000.0, 40_000_000.0],
        session_id=3,
    )
    assert ok is True
    assert host.place_calls and host.place_calls[0][:2] == ("KRW-BTC", 0.6)
    plan = host._twap_sell_plans["KRW-BTC"]
    assert plan["next_idx"] == 1
    pending = host.order_service.get_pending("KRW-BTC", side="SELL")
    assert pending.get("execution_mode") == "twap_market"
    assert fired, "다음 확인 타이머가 등록되어야 한다"


def test_run_next_twap_sell_slice_skips_dust_and_pops(monkeypatch):
    _app()
    monkeypatch.setattr(QTimer, "singleShot", staticmethod(lambda *a: None))
    host = _sell_host(_ACTIVE_CHANCE)
    host._twap_sell_plans["KRW-BTC"] = {
        "quantities": [0.04],
        "next_idx": 0,
        "interval_sec": 8,
        "session_id": 3,
        "curr_price": 100.0,
        "skipped_slices": 0,
        "skipped_notional_krw": 0.0,
    }
    assert twap_mod._run_next_twap_sell_slice(host, "KRW-BTC") is False
    assert "KRW-BTC" not in host._twap_sell_plans
    assert host.place_calls == []


def test_schedule_next_twap_sell_slice(monkeypatch):
    _app()
    fired = []
    monkeypatch.setattr(QTimer, "singleShot", staticmethod(lambda *args: fired.append(args)))
    host = _sell_host(_ACTIVE_CHANCE)
    host._twap_sell_plans["KRW-BTC"] = {
        "quantities": [0.5, 0.5],
        "next_idx": 1,
        "interval_sec": 8,
        "session_id": 3,
        "curr_price": 100.0,
        "skipped_slices": 0,
        "skipped_notional_krw": 0.0,
    }
    twap_mod._schedule_next_twap_sell_slice(host, "KRW-BTC")
    assert fired and fired[0][0] == 8000


def test_twap_sell_plans_roundtrip_store(tmp_path):
    store = ReconciliationStore(str(tmp_path / "r.json"))
    payload = {
        "pending_orders": {},
        "manual_review_queue": {},
        "orphan_events": [],
        "reserved_krw_by_ticker": {},
        "twap_buy_plans": {},
        "twap_sell_plans": {
            "KRW-BTC": {
                "quantities": [0.5],
                "next_idx": 0,
                "interval_sec": 8,
                "session_id": 1,
                "curr_price": 100.0,
                "skipped_slices": 0,
                "skipped_notional_krw": 0.0,
            }
        },
        "active_session_id": 1,
    }
    assert store.save(payload) is True
    loaded = store.load()
    assert loaded["twap_sell_plans"]["KRW-BTC"]["quantities"] == [0.5]
    clean = lifecycle_ops._sanitize_twap_sell_plans(loaded["twap_sell_plans"])
    assert clean["KRW-BTC"]["quantities"] == [0.5]
