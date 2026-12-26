"""ISSUE-004/012/013 + docs/backtest regression tests (PROJECT_AUDIT.md Phase 3).

Each test pins the fixed behavior. They fail on the pre-fix code.
"""

import base64
import inspect
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from upbit_autotrader.controllers.history_controller import (
    _resolve_backtest_params,
    _timestamped_report_name,
    _write_history_csv,
)
from upbit_autotrader.controllers.trading_controller import TraderTradingController
from upbit_autotrader.core.config import Config
from upbit_autotrader.execution.reconciliation_store import ReconciliationStore
from upbit_autotrader.services.order_service import UpbitOrderService

ROOT = Path(__file__).resolve().parents[1]


def _b64_codec_roundtrip():
    from upbit_autotrader.services import settings_store

    def _enc(text):
        return base64.b64encode(str(text or "").encode("utf-8")).decode("ascii")

    def _dec(payload):
        return base64.b64decode(payload.encode("ascii")).decode("utf-8")

    return settings_store, _enc, _dec


class _Check:
    def __init__(self, checked=False):
        self._checked = bool(checked)

    def isChecked(self):
        return self._checked


class _Text:
    def __init__(self, value=""):
        self._value = str(value)

    def text(self):
        return self._value


class _Spin:
    def __init__(self, value=0.0):
        self._value = value

    def value(self):
        return self._value


class _Combo:
    def __init__(self, value=""):
        self._value = str(value)

    def currentText(self):
        return self._value


class _DummyLogger:
    def info(self, *args, **kwargs):
        return None

    def warning(self, *args, **kwargs):
        return None

    def error(self, *args, **kwargs):
        return None

    def debug(self, *args, **kwargs):
        return None


class _StubTable:
    def setRowCount(self, _n):
        return None

    def setUpdatesEnabled(self, _on):
        return None

    def insertRow(self, _row):
        return None

    def setItem(self, _row, _col, _item):
        return None


class _StubButton:
    def setEnabled(self, _on):
        return None


class _StubLabel:
    def setText(self, _text):
        return None


# ---------------------------------------------------------------------------
# ISSUE-004: OFF minimal persistence + startup full recovery
# ---------------------------------------------------------------------------

def _persist_trader(tmp_path, persist_on):
    from upbit_autotrader.controllers.trading_parts import lifecycle_ops

    store = ReconciliationStore(str(tmp_path / "reconciliation_state.json"))
    host = SimpleNamespace(
        order_service=UpbitOrderService(),
        reconciliation_store=store,
        persist_reconciliation_state=persist_on,
        _manual_review_queue={},
        _orphan_events=[],
        _reserved_krw_by_ticker={},
        _twap_buy_plans={},
        _active_session_id=3,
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
        setattr(host, name, getattr(lifecycle_ops, name).__get__(host))
    return host


def test_off_force_persist_saves_minimal_pending(tmp_path):
    host = _persist_trader(tmp_path, persist_on=False)
    host.order_service.mark_pending("KRW-BTC", "BUY", "uuid-off-1")

    assert host._persist_reconciliation_state(force=True) is True
    saved = json.loads((tmp_path / "reconciliation_state.json").read_text(encoding="utf-8"))
    assert saved["pending_orders"]
    assert "uuid-off-1" in json.dumps(saved, ensure_ascii=False)
    assert saved["manual_review_queue"] == {}
    assert saved["active_session_id"] == 3


def test_off_periodic_persist_skips_write(tmp_path):
    host = _persist_trader(tmp_path, persist_on=False)
    host.order_service.mark_pending("KRW-BTC", "BUY", "uuid-off-2")

    assert host._persist_reconciliation_state(force=False) is False
    assert not (tmp_path / "reconciliation_state.json").exists()


def test_off_load_restores_minimal_pending_only(tmp_path):
    writer = _persist_trader(tmp_path, persist_on=False)
    writer.order_service.mark_pending("KRW-BTC", "BUY", "uuid-off-3")
    assert writer._persist_reconciliation_state(force=True) is True

    reader = _persist_trader(tmp_path, persist_on=False)
    reader._load_reconciliation_state()
    pending = reader.order_service.get_pending("KRW-BTC")
    assert pending is not None and pending.get("uuid") == "uuid-off-3"
    assert reader._manual_review_queue == {}


class _LiveStartTrader(TraderTradingController):
    def __init__(self, store_path, open_orders):
        self.upbit = SimpleNamespace(
            get_open_orders=lambda market=None, state=None: list(open_orders),
            get_order=lambda uuid: {"uuid": uuid, "state": "wait"},
        )
        self.is_connected = True
        self.order_service = UpbitOrderService()
        self.pending_orders = self.order_service.pending_orders
        self.universe = {}
        self.balance = 0.0
        self.daily_start_equity_krw = 0.0
        self.logger = _DummyLogger()
        self.logs = []
        self.chk_paper_trading = _Check(False)
        self.chk_manual_review_on_timeout = _Check(True)
        self.input_coins = _Text("KRW-BTC")
        self.combo_candle = _Combo("일봉")
        self.table = _StubTable()
        self.btn_start = _StubButton()
        self.btn_stop = _StubButton()
        self.status_trading = _StubLabel()
        self.status_realtime = _StubLabel()
        self.reconciliation_store = ReconciliationStore(store_path)
        self.persist_reconciliation_state = False
        self.price_restarted = False
        self.regime_restarted = False
        self.synced = False

    def log(self, msg="", *args, **kwargs):
        self.logs.append(str(msg))

    def calculate_target_price(self, ticker, interval):
        return 100.0

    def calculate_ma(self, ticker, interval, period=5):
        return 90.0

    def set_table_item(self, *args, **kwargs):
        return None

    def refresh_manual_review_table(self):
        return None

    def _fetch_account_holdings(self):
        return []

    def _calculate_current_equity(self):
        return {}

    def _build_holdings_map(self, account_holdings):
        return {}

    def _sync_account_holdings_to_universe(self, account_holdings=None, include_external=None):
        self.synced = True

    def _restart_price_thread(self, coins):
        self.price_restarted = True
        return True

    def _restart_market_regime_thread(self):
        self.regime_restarted = True


def test_start_trading_recovers_exchange_open_orders_when_persist_off(tmp_path):
    trader = _LiveStartTrader(
        str(tmp_path / "reconciliation_state.json"),
        [{"uuid": "open-uuid-1", "market": "KRW-BTC", "state": "wait"}],
    )
    trader.start_trading()

    assert trader.is_running is True
    assert trader.price_restarted is True
    assert "open-uuid-1" in trader._manual_review_queue
    assert any("미체결" in entry for entry in trader.logs)


# ---------------------------------------------------------------------------
# ISSUE-012: timestamped reports + atomic CSV
# ---------------------------------------------------------------------------

def test_timestamped_report_names_carry_prefix_and_stamp():
    first = _timestamped_report_name("backtest_report")
    second = _timestamped_report_name("analytics_report")
    assert first.startswith("backtest_report_") and first.endswith(".html")
    assert second.startswith("analytics_report_") and second.endswith(".html")
    assert first != "backtest_report.html"
    assert second != "analytics_report.html"


def test_write_history_csv_roundtrip(tmp_path):
    target = str(tmp_path / "hist.csv")
    rows = [{"timestamp": "2026-01-01T00:00:00", "ticker": "KRW-BTC", "fee_krw": 5}]
    assert _write_history_csv(target, rows) is True
    text = Path(target).read_text(encoding="utf-8-sig")
    assert "KRW-BTC" in text and "fee_krw" in text
    assert not (tmp_path / "hist.csv.tmp").exists()


def test_csv_atomic_failure_keeps_existing_file(tmp_path, monkeypatch):
    target = tmp_path / "hist.csv"
    target.write_text("기존,내용\n", encoding="utf-8-sig")

    def _boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", _boom)
    assert _write_history_csv(str(target), [{"ticker": "KRW-ETH"}]) is False
    assert target.read_text(encoding="utf-8-sig") == "기존,내용\n"


def test_backtest_params_follow_ui_settings():
    host = SimpleNamespace(
        spin_paper_seed_krw=_Spin(5_000_000.0),
        spin_paper_fee_bps=_Spin(10.0),
        spin_paper_slippage_bps=_Spin(20.0),
        combo_candle=_Combo("1시간"),
    )
    capital, commission, interval = _resolve_backtest_params(host)
    assert capital == 5_000_000.0
    assert commission == pytest.approx((10.0 + 20.0) / 10000.0)
    assert interval == "minute60"


def test_backtest_params_default_without_widgets():
    capital, commission, interval = _resolve_backtest_params(SimpleNamespace())
    assert capital == float(Config.DEFAULT_PAPER_SEED_KRW)
    assert commission == pytest.approx(
        (float(Config.DEFAULT_PAPER_FEE_BPS) + float(Config.DEFAULT_PAPER_SLIPPAGE_BPS)) / 10000.0
    )
    assert interval == "day"


def test_backtest_engine_default_commission_unchanged():
    from upbit_autotrader.backtesting.engine import UpbitBacktestEngine

    param = inspect.signature(UpbitBacktestEngine.run_backtest).parameters["commission"]
    assert param.default == 0.0005


# ---------------------------------------------------------------------------
# ISSUE-013: Discord webhook DPAPI encryption
# ---------------------------------------------------------------------------

def test_webhook_saved_encrypted_and_reloaded(tmp_path, monkeypatch):
    settings_store, _enc, _dec = _b64_codec_roundtrip()
    monkeypatch.setattr(settings_store, "encrypt_dpapi", _enc)
    monkeypatch.setattr(settings_store, "decrypt_dpapi", _dec)

    target = str(tmp_path / "settings.json")
    secret = "https://discord.com/api/webhooks/abc123"
    assert settings_store.save_settings(target, {"discord_webhook": secret}) is None
    raw = Path(target).read_text(encoding="utf-8")
    assert "abc123" not in raw
    assert settings_store.load_settings(target)["discord_webhook"] == secret


def test_webhook_legacy_plaintext_loads(tmp_path):
    from upbit_autotrader.services import settings_store

    target = tmp_path / "settings.json"
    target.write_text(
        json.dumps({"discord_webhook": "https://plain-legacy-hook"}),
        encoding="utf-8",
    )
    assert settings_store.load_settings(str(target))["discord_webhook"] == "https://plain-legacy-hook"


def test_webhook_dpapi_failure_stores_nothing_readable(tmp_path, monkeypatch):
    from upbit_autotrader.services import settings_store
    from upbit_autotrader.services.security import DPAPIError

    def _boom(_text):
        raise DPAPIError("DPAPI is only available on Windows.")

    monkeypatch.setattr(settings_store, "encrypt_dpapi", _boom)
    target = str(tmp_path / "settings.json")
    settings_store.save_settings(target, {"discord_webhook": "https://discord.com/api/webhooks/zzz"})
    raw = Path(target).read_text(encoding="utf-8")
    assert "zzz" not in raw
    assert settings_store.load_settings(target)["discord_webhook"] == ""


def test_reconciliation_store_preserves_twap_plans(tmp_path):
    store = ReconciliationStore(str(tmp_path / "reconciliation_state.json"))
    plans = {"KRW-BTC": {"slices": [1000.0], "next_idx": 0, "interval_sec": 8,
                         "session_id": 1, "curr_price": 1.0,
                         "skipped_slices": 0, "skipped_notional_krw": 0.0}}
    assert store.save({"pending_orders": {}, "twap_buy_plans": plans}) is True
    assert store.load()["twap_buy_plans"] == plans


# ---------------------------------------------------------------------------
# Docs / audit follow-ups
# ---------------------------------------------------------------------------

def test_tooltip_order_ticket_documents_limit_order_check_only():
    tip = Config.TOOLTIPS["order_ticket"]
    assert "시장가" in tip and "최유리" in tip
    assert "검증" in tip
    assert "지정가/최유리를 지원" not in tip


def test_agents_md_points_to_claude():
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    assert "CLAUDE.md" in text


def test_requirements_header_not_stale():
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "229 passed" not in text


def test_followups_n1_n4_status_recorded():
    text = (ROOT / "specs" / "001-ui-ux-overhaul" / "followups.md").read_text(encoding="utf-8")
    assert "N1" in text and "UniverseInitThread" in text
    assert "N4" in text and "order/test" in text
