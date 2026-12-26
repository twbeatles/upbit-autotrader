"""ISSUE-005/006/007/010/011 regression tests (PROJECT_AUDIT.md Phase 2).

Each test pins the fixed behavior. They fail on the pre-fix code.
"""

import json
import os
import threading
import types

from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import QApplication

from upbit_autotrader.app import runtime_ops
from upbit_autotrader.controllers.settings_field_specs import COMMON_FIELD_SPECS
from upbit_autotrader.controllers.trading_controller import TraderTradingController
from upbit_autotrader.controllers.trading_parts import (
    lifecycle_ops,
    market_regime_ops,
    session_ops,
)
from upbit_autotrader.controllers.trading_parts.execution import (
    reconcile as reconcile_mod,
)
from upbit_autotrader.controllers.trading_parts.execution import twap as twap_mod
from upbit_autotrader.controllers.ui_parts.advanced_tab import (
    market_regime_group,
)
from upbit_autotrader.core.config import Config
from upbit_autotrader.market_regime.engine import (
    MarketRegimeOutput,
    build_neutral_market_regime_output,
)
from upbit_autotrader.runtime.price_thread import PriceUpdateThread
from upbit_autotrader.runtime.universe_init_thread import UniverseInitThread
from upbit_autotrader.services.order_service import UpbitOrderService


def _app():
    os.environ.setdefault("QT_QT_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication(["pytest-audit-phase2"])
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


class _Check:
    def __init__(self, checked=False):
        self._checked = bool(checked)

    def isChecked(self):
        return self._checked


class _Spin:
    def __init__(self, value=0.0):
        self._value = value

    def value(self):
        return self._value


class _Text:
    def __init__(self, value=""):
        self._value = str(value)

    def text(self):
        return self._value


class _Combo:
    def __init__(self, value=""):
        self._value = str(value)

    def currentText(self):
        return self._value


# ---------------------------------------------------------------------------
# ISSUE-010: indicator WS shutdown + restart race
# ---------------------------------------------------------------------------

class _FakeWsClient:
    def __init__(self):
        self.stopped = False

    def stop(self):
        self.stopped = True


def test_price_thread_stop_closes_both_ws_clients():
    thread = PriceUpdateThread()
    first = _FakeWsClient()
    second = _FakeWsClient()
    thread._ws_client = first  # type: ignore[attr-defined]
    thread._ws_info_client = second  # type: ignore[attr-defined]

    thread.stop()

    assert first.stopped is True
    assert second.stopped is True


class _StuckThread:
    """Thread double that stays alive after stop+wait."""

    def __init__(self):
        self.running = True
        self.coins_set = None
        self.started = False
        self.stopped = False

    def isRunning(self):
        return self.running

    def stop(self):
        self.stopped = True

    def wait(self, _ms):
        return True

    def isFinished(self):
        return False

    def set_coins(self, coins):
        self.coins_set = list(coins)

    def start(self):
        self.started = True


class _IdleThread(_StuckThread):
    def __init__(self):
        super().__init__()
        self.running = False


def _restart_host(thread):
    host = types.SimpleNamespace()
    host.price_thread = thread
    host.logs = []
    host.log = lambda msg="", *a, **k: host.logs.append(str(msg))
    host.logger = _DummyLogger()
    return host


def test_restart_price_thread_defers_when_thread_stays_alive():
    host = _restart_host(_StuckThread())

    ok = runtime_ops._restart_price_thread(host, ["KRW-BTC"])

    assert ok is False
    assert host.price_thread.started is False
    assert host.price_thread.coins_set is None
    assert any("연기" in message for message in host.logs)


def test_restart_price_thread_reuses_idle_thread():
    host = _restart_host(_IdleThread())

    ok = runtime_ops._restart_price_thread(host, ["KRW-BTC"])

    assert ok is True
    assert host.price_thread.started is True
    assert host.price_thread.coins_set == ["KRW-BTC"]


# ---------------------------------------------------------------------------
# ISSUE-006: fail-closed target configuration
# ---------------------------------------------------------------------------

def _regime_host(stale, score=80.0, fail_closed=True, components_text=None):
    market_regime_ops.bind_runtime(
        Config=Config,
        build_neutral_market_regime_output=build_neutral_market_regime_output,
    )
    host = types.SimpleNamespace()
    host.chk_use_market_regime_filter = _Check(True)
    host.chk_use_market_regime_risk_scaling = _Check(False)
    host.chk_market_regime_use_fear_greed = _Check(True)
    host.chk_market_regime_use_etf_flow = _Check(False)
    host.chk_fail_closed_on_stale_market_regime = _Check(fail_closed)
    host.spin_market_regime_min_score = _Spin(55.0)
    host.spin_market_regime_refresh_sec = _Spin(60)
    host.spin_market_regime_top_n = _Spin(20)
    if components_text is not None:
        host.input_fail_closed_stale_components = _Text(components_text)
    host.market_regime_output = MarketRegimeOutput(
        market_regime_score=score,
        risk_multiplier=1.0,
        label="risk_on",
        stale_components=list(stale),
    )
    host.market_regime_snapshot = types.SimpleNamespace(as_of="2026-12-26T00:00:00+00:00")
    host.logs = []
    host.log = lambda msg="", *a, **k: host.logs.append(str(msg))
    return host


def test_fail_closed_default_ignores_fear_greed_only_stale():
    host = _regime_host(["fear_greed"])

    assert market_regime_ops._apply_market_regime_filter(host, "KRW-BTC") is True


def test_fail_closed_blocks_configured_fear_greed_stale():
    host = _regime_host(
        ["fear_greed"],
        components_text="local_breadth,btc_trend_vol,fear_greed",
    )

    assert market_regime_ops._apply_market_regime_filter(host, "KRW-BTC") is False
    assert any("fear_greed" in message for message in host.logs)


def test_fail_closed_off_passes_core_stale():
    host = _regime_host(["local_breadth"], fail_closed=False)

    assert market_regime_ops._apply_market_regime_filter(host, "KRW-BTC") is True


def test_fail_closed_components_have_fieldspec_tooltip_and_widget():
    keys = {spec.key for spec in COMMON_FIELD_SPECS}
    assert "fail_closed_stale_components" in keys
    assert "fail_closed_stale_components" in Config.TOOLTIPS

    _app()
    holder = types.SimpleNamespace()
    holder.group = market_regime_group.build_market_regime_group(holder)

    assert holder.input_fail_closed_stale_components.text() == (
        Config.DEFAULT_FAIL_CLOSED_STALE_COMPONENTS
    )
    assert holder.input_fail_closed_stale_components.toolTip() != ""


# ---------------------------------------------------------------------------
# ISSUE-007: TWAP slice validation, dust skip counting, plan persistence
# ---------------------------------------------------------------------------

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

_SUSPENDED_CHANCE = {
    "market": {
        "id": "KRW-BTC",
        "state": "suspended",
        "bid_types": ["price", "limit"],
        "ask_types": ["market", "limit"],
        "bid": {"min_total": "5000"},
        "ask": {"min_total": "5000"},
    }
}


class _TwapHost:
    def __init__(self, chance):
        self.chance = chance
        self.order_service = UpbitOrderService()
        self.universe = {"KRW-BTC": {}}
        self._twap_buy_plans: dict = {}
        self.logs: list = []
        self.place_calls: list = []
        self.reserved: list = []
        self.released: list = []
        self.poll_calls: list = []
        self.dirty = False
        self.logger = _DummyLogger()

    def check_buy_execution(self, *args, **kwargs):
        self.poll_calls.append((args, kwargs))
        return None

    def _ensure_order_stability_state(self):
        if not hasattr(self, "_twap_buy_plans") or self._twap_buy_plans is None:
            self._twap_buy_plans = {}

    def _get_spin_value(self, _name, default):
        return default

    def _is_paper_mode(self):
        return False

    def _api_get_order_chance(self, _ticker):
        return self.chance

    def _reserve_krw_for_buy(self, ticker, amount, session_id=0):
        self.reserved.append((ticker, amount))
        return True

    def _release_reserved_krw(self, ticker):
        self.released.append(ticker)

    def _place_buy_order(self, ticker, amount, session_id=0, source=""):
        self.place_calls.append((ticker, amount, source))
        result = {"uuid": f"twap-{len(self.place_calls)}"}
        self.order_service.mark_pending(
            ticker,
            "BUY",
            result["uuid"],
            session_id=session_id,
            source=source,
        )
        return True, result, ""

    def _resolve_market_regime_fields(self, pending=None, info=None):
        return {}

    def _mark_reconciliation_dirty(self):
        self.dirty = True

    def set_table_item(self, *args, **kwargs):
        return None

    def log(self, msg="", *args, **kwargs):
        self.logs.append(str(msg))


def _patch_single_shot(monkeypatch):
    fired: list = []
    monkeypatch.setattr(
        QTimer, "singleShot", staticmethod(lambda *args: fired.append(args))
    )
    return fired


def test_twap_skips_dust_slice_and_counts_it(monkeypatch):
    _app()
    fired = _patch_single_shot(monkeypatch)
    host = _TwapHost(_ACTIVE_CHANCE)

    ok = twap_mod._start_twap_buy(
        host, "KRW-BTC", 50000.0, [3000.0, 10000.0], 7
    )

    assert ok is True
    assert host.place_calls == [("KRW-BTC", 10000.0, "twap_buy_2/2")]
    plan = host._twap_buy_plans["KRW-BTC"]
    assert plan["skipped_slices"] == 1
    assert plan["skipped_notional_krw"] == 3000.0
    pending = host.order_service.get_pending("KRW-BTC", side="BUY")
    assert pending is not None
    assert int(pending.get("twap_skipped_slices", 0)) == 1
    assert host.dirty is True
    assert len(fired) == 1
    assert fired[0][0] == 2000


def test_twap_slice_blocked_by_suspended_market(monkeypatch):
    _app()
    _patch_single_shot(monkeypatch)
    host = _TwapHost(_SUSPENDED_CHANCE)
    host._twap_buy_plans["KRW-BTC"] = {
        "slices": [10000.0],
        "next_idx": 0,
        "interval_sec": 8,
        "session_id": 7,
        "curr_price": 50000.0,
        "skipped_slices": 0,
        "skipped_notional_krw": 0.0,
    }

    ok = twap_mod._run_next_twap_buy_slice(host, "KRW-BTC")

    assert ok is False
    assert host.place_calls == []
    assert "KRW-BTC" not in host._twap_buy_plans
    assert any("슬라이스 검증 실패" in message for message in host.logs)


def _recon_host():
    host = types.SimpleNamespace()
    host.order_service = UpbitOrderService()
    host.pending_orders = host.order_service.pending_orders
    host._manual_review_queue = {}
    host._orphan_events = []
    host._reserved_krw_by_ticker = {}
    host._twap_buy_plans = {
        "KRW-BTC": {
            "slices": [10000.0, 10000.0],
            "next_idx": 1,
            "interval_sec": 8,
            "session_id": 3,
            "curr_price": 50000.0,
            "skipped_slices": 1,
            "skipped_notional_krw": 3000.0,
        }
    }
    host._active_session_id = 3
    host._reconciliation_dirty = False
    host.persist_reconciliation_state = True
    host.strategy_perf_tracker = None
    host.logger = _DummyLogger()
    host.logs = []
    host.log = lambda msg="", *a, **k: host.logs.append(str(msg))
    return host


def test_twap_plans_survive_reconciliation_roundtrip():
    host = _recon_host()

    state = lifecycle_ops._build_reconciliation_state(host)
    assert "twap_buy_plans" in state
    json.dumps(state["twap_buy_plans"])
    assert state["twap_buy_plans"]["KRW-BTC"]["next_idx"] == 1
    assert state["twap_buy_plans"]["KRW-BTC"]["skipped_slices"] == 1

    restored = _recon_host()
    restored._twap_buy_plans = {}
    restored.reconciliation_store = types.SimpleNamespace(load=lambda: state)
    lifecycle_ops._load_reconciliation_state(restored)

    assert restored._twap_buy_plans["KRW-BTC"]["next_idx"] == 1
    assert restored._twap_buy_plans["KRW-BTC"]["skipped_notional_krw"] == 3000.0


def test_restored_twap_plan_resumes_without_buy_pending():
    host = _recon_host()
    host.is_running = True
    host._active_session_id = 9
    scheduled: list = []
    host._schedule_next_twap_buy_slice = lambda ticker: scheduled.append(ticker)

    reconcile_mod._resume_restored_twap_plans(host)

    assert scheduled == ["KRW-BTC"]
    assert host._twap_buy_plans["KRW-BTC"]["session_id"] == 9


def test_restored_twap_plan_skipped_when_buy_pending_exists():
    host = _recon_host()
    host.is_running = True
    host._active_session_id = 9
    host.order_service.mark_pending("KRW-BTC", "BUY", "uuid-1")
    scheduled: list = []
    host._schedule_next_twap_buy_slice = lambda ticker: scheduled.append(ticker)

    reconcile_mod._resume_restored_twap_plans(host)

    assert scheduled == []


# ---------------------------------------------------------------------------
# ISSUE-005: stop-loss-only REST evaluation while the feed is stale
# ---------------------------------------------------------------------------

class _StaleUpbit:
    def __init__(self, price):
        self.price = price
        self.sell_calls: list = []
        self.buy_calls: list = []

    def get_current_price(self, ticker):
        return float(self.price)

    def buy_market_order(self, ticker, amount, identifier=None):
        self.buy_calls.append((ticker, amount, identifier))
        return {"uuid": f"buy-{len(self.buy_calls)}"}

    def sell_market_order(self, ticker, qty, identifier=None):
        self.sell_calls.append((ticker, qty, identifier))
        return {"uuid": f"sell-{len(self.sell_calls)}"}


class _TableStub:
    def __init__(self):
        self._items: dict = {}

    def setUpdatesEnabled(self, _enabled):
        return None

    def setItem(self, row, col, item):
        self._items[(row, col)] = item

    def item(self, row, col):
        return self._items.get((row, col))


class _CellStub:
    def __init__(self, text="-"):
        self._text = text

    def setText(self, value):
        self._text = str(value)

    def text(self):
        return self._text

    def setForeground(self, _color):
        return None


class _StaleTrader(TraderTradingController):
    def __init__(self, price):
        self.upbit = _StaleUpbit(price)
        self.is_connected = True
        self.order_service = UpbitOrderService()
        self.pending_orders = self.order_service.pending_orders
        self.logger = _DummyLogger()
        self.logs: list = []
        self.universe = {
            "KRW-BTC": {
                "state": "보유중",
                "row": 0,
                "qty": 1.0,
                "buy_price": 100000.0,
                "current": 100000.0,
                "invest_amt": 100000.0,
                "high_since_buy": 100000.0,
                "max_profit_rate": 0.0,
                "ui_items": {},
            },
            "KRW-ETH": {
                "state": "감시중",
                "row": 1,
                "qty": 0,
                "buy_price": 0.0,
                "current": 0.0,
                "invest_amt": 0.0,
                "high_since_buy": 0.0,
                "max_profit_rate": 0.0,
                "ui_items": {},
            },
        }
        self.table = _TableStub()
        self.spin_loss = _Spin(3.0)
        self.spin_ts_start = _Spin(5.0)
        self.spin_ts_stop = _Spin(2.0)
        self.is_running = True
        self._stale_sell_only_evaluated = False
        self._last_price_update_ts = 0.0
        self._price_feed_recovery_attempted = False
        self.strategy = None
        self.balance = 100000.0
        self.sell_polls: list = []

    def check_sell_execution(self, *args, **kwargs):
        self.sell_polls.append((args, kwargs))
        return None

    def _is_paper_mode(self):
        return False

    def _api_get_order_chance(self, _ticker):
        return dict(_ACTIVE_CHANCE)

    def set_table_item(self, row, col, text, bg_color):
        self.table.setItem(row, col, _CellStub(text))

    def log(self, msg="", *args, **kwargs):
        self.logs.append(str(msg))


def test_stale_evaluates_stop_loss_once_without_new_entry(monkeypatch):
    _app()
    fired = _patch_single_shot(monkeypatch)
    trader = _StaleTrader(90000.0)
    trader._bind_market_regime_runtime()

    first = trader._evaluate_stale_sell_only()
    second = trader._evaluate_stale_sell_only()

    assert first is True
    assert second is False
    assert len(trader.upbit.sell_calls) == 1
    assert trader.upbit.buy_calls == []
    assert trader.order_service.has_pending("KRW-BTC", side="SELL") is True
    assert trader.order_service.has_pending("KRW-ETH", side="BUY") is False
    assert len(fired) == 1
    assert fired[0][0] == 2000


def test_stale_evaluation_rearms_after_price_update(monkeypatch):
    _app()
    _patch_single_shot(monkeypatch)
    trader = _StaleTrader(99500.0)
    trader._bind_market_regime_runtime()

    assert trader._evaluate_stale_sell_only() is True
    assert trader.upbit.sell_calls == []
    assert trader._evaluate_stale_sell_only() is False

    trader.on_price_update({"KRW-UNKNOWN": 1.0})
    assert trader._stale_sell_only_evaluated is False
    trader.upbit.price = 90000.0
    assert trader._evaluate_stale_sell_only() is True
    assert len(trader.upbit.sell_calls) == 1


def test_stale_evaluation_skips_holding_with_live_sell_pending(monkeypatch):
    _app()
    _patch_single_shot(monkeypatch)
    trader = _StaleTrader(90000.0)
    trader._bind_market_regime_runtime()
    trader.order_service.mark_pending("KRW-BTC", "SELL", "pre-existing")

    assert trader._evaluate_stale_sell_only() is True
    assert trader.upbit.sell_calls == []


# ---------------------------------------------------------------------------
# ISSUE-011: startup init network off the UI thread
# ---------------------------------------------------------------------------

def test_universe_init_thread_collects_off_main_thread():
    _app()
    main_id = threading.get_ident()
    worker_ids: list = []

    def _target(ticker, _interval):
        worker_ids.append(threading.get_ident())
        QThread.msleep(50)
        return 100.0

    def _ma(ticker, _interval):
        QThread.msleep(10)
        return 90.0

    received: list = []
    received_thread_ids: list = []
    failed: list = []

    def _on_ready(payload):
        received_thread_ids.append(threading.get_ident())
        received.append(payload)

    thread = UniverseInitThread(
        ["KRW-BTC", "KRW-ETH"],
        {"KRW-BTC": {"qty": 0.0, "buy_price": 0.0, "current_price": 0.0}},
        "minute240",
        _target,
        _ma,
        lambda ticker: 95.0,
    )
    thread.coin_ready.connect(_on_ready)
    thread.coin_failed.connect(lambda ticker, reason: failed.append(ticker))
    thread.start()
    app = _app()
    for _ in range(1000):
        if thread.isFinished():
            break
        app.processEvents()
        QThread.msleep(10)
    app.processEvents()
    assert thread.wait(10000) is True

    assert failed == []
    assert [item["ticker"] for item in received] == ["KRW-BTC", "KRW-ETH"]
    assert received[0]["target"] == 100.0
    assert received[1]["current_price"] == 95.0
    assert worker_ids != []
    assert all(worker_id != main_id for worker_id in worker_ids)
    assert received_thread_ids != []
    assert all(tid == main_id for tid in received_thread_ids)


class _InitTable:
    def __init__(self):
        self.rows = 0
        self._items: dict = {}

    def setRowCount(self, count):
        self.rows = count

    def insertRow(self, row):
        self.rows = max(self.rows, row + 1)

    def setItem(self, row, col, item):
        self._items[(row, col)] = item

    def item(self, row, col):
        return self._items.get((row, col))

    def setUpdatesEnabled(self, _enabled):
        return None


class _InitLabel:
    def __init__(self):
        self.value = ""
        self.history: list = []

    def setText(self, value):
        self.value = str(value)
        self.history.append(str(value))


class _InitButton:
    def __init__(self):
        self.enabled = True

    def setEnabled(self, enabled):
        self.enabled = bool(enabled)


class _InitStrategy:
    def __init__(self, worker_ids, main_id):
        self._worker_ids = worker_ids
        self._main_id = main_id
        self.holdings_started: list = []

    def calculate_target_price(self, ticker, _interval):
        self._worker_ids.append(threading.get_ident())
        QThread.msleep(150)
        return 100.0

    def calculate_ma(self, ticker, _interval, period=5):
        return 90.0

    def set_holding_start(self, ticker):
        assert threading.get_ident() == self._main_id
        self.holdings_started.append(ticker)

    def clear_partial_profit(self, ticker):
        return None


class _InitTrader(TraderTradingController):
    def __init__(self, worker_ids, main_id):
        self._worker_ids = worker_ids
        self._main_id = main_id
        self.upbit = object()
        self.is_connected = True
        self.input_coins = _Text("KRW-BTC,KRW-ETH")
        self.combo_candle = _Combo(Config.DEFAULT_CANDLE)
        self.table = _InitTable()
        self.btn_start = _InitButton()
        self.btn_stop = _InitButton()
        self.status_trading = _InitLabel()
        self.status_realtime = _InitLabel()
        self.price_thread = _IdlePriceThread()
        self.order_service = UpbitOrderService()
        self.pending_orders = self.order_service.pending_orders
        self.logger = _DummyLogger()
        self.logs: list = []
        self.universe = {}
        self.is_running = False
        self.daily_loss_triggered = False
        self.balance = 100000.0
        self.initial_balance = 100000.0
        self.strategy = _InitStrategy(worker_ids, main_id)
        self._universe_init_async = True
        self._indicator_cache = {}
        self._indicator_cache_ttl_sec = {}
        self._active_session_id = 0

    def _is_paper_mode(self):
        return False

    def _allow_paper_without_login(self):
        return False

    def get_account_holdings(self):
        return []

    def calculate_target_price(self, ticker, interval):
        raise AssertionError("sync path must not run")

    def calculate_ma(self, ticker, interval, period=5):
        raise AssertionError("sync path must not run")

    def set_table_item(self, row, col, text, bg_color):
        return None

    def log(self, msg="", *args, **kwargs):
        self.logs.append(str(msg))


class _IdlePriceThread:
    def __init__(self):
        self.coins = []
        self.running = False

    def set_coins(self, coins):
        self.coins = list(coins)

    def isRunning(self):
        return self.running

    def start(self):
        self.running = True


def test_start_trading_init_runs_off_ui_thread_and_stays_responsive(monkeypatch):
    _app()
    main_id = threading.get_ident()
    worker_ids: list = []
    ticks: list = []
    timer = QTimer()
    timer.setInterval(50)
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start()
    try:
        trader = _InitTrader(worker_ids, main_id)
        monkeypatch.setattr(
            session_ops, "pyupbit", types.SimpleNamespace(
                get_current_price=lambda ticker: 95.0
            ),
        )
        monkeypatch.setattr(
            session_ops,
            "_make_offthread_ma_fn",
            lambda self: (lambda ticker, interval: 90.0),
        )

        trader.start_trading()
    finally:
        timer.stop()

    assert trader.is_running is True
    assert set(trader.universe.keys()) == {"KRW-BTC", "KRW-ETH"}
    assert trader.price_thread.coins == ["KRW-BTC", "KRW-ETH"]
    assert worker_ids != []
    assert all(worker_id != main_id for worker_id in worker_ids)
    assert len(ticks) >= 1
    assert any("초기화 중" in text for text in trader.status_realtime.history)
