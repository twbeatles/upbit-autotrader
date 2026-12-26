"""EXT-001~008 회귀 테스트 (읽기 전용 감사 범위의 수정 검증)."""

import json
import threading
import time
from types import SimpleNamespace

import pandas as pd

from upbit_autotrader.backtesting.engine import BacktestResult, UpbitBacktestEngine
from upbit_autotrader.controllers.batch_controller import TraderBatchController
from upbit_autotrader.market_regime.engine import (
    MarketRegimeSnapshot,
    build_market_regime_output,
)
from upbit_autotrader.notifications import notifiers as notifiers_mod
from upbit_autotrader.strategies.engine import StrategyConfig, StrategyEngine


def _engine_trader(**kwargs):
    base = {"daily_start_equity_krw": 10_000_000.0, "initial_balance": 10_000_000.0,
            "total_realized_profit": 0.0, "strategy": None}
    base.update(kwargs)
    return SimpleNamespace(**base)


def test_ext002_single_mode_uses_ensemble_threshold():
    trader = _engine_trader()
    engine = StrategyEngine(trader)
    # 목표가 미달·MA 상회라 점수는 40점이다.
    info = {"target": 100.0, "ma5": 90.0}
    snapshot = {"adx": 30.0}
    cfg30 = StrategyConfig(enabled=True, mode="single",
                           single_strategy="volatility_breakout",
                           ensemble_threshold=30.0)
    sig = engine.evaluate_entry("KRW-BTC", 95.0, info, snapshot, cfg30)
    assert sig.action == "BUY"
    cfg60 = StrategyConfig(enabled=True, mode="single",
                           single_strategy="volatility_breakout",
                           ensemble_threshold=60.0)
    sig2 = engine.evaluate_entry("KRW-BTC", 95.0, info, snapshot, cfg60)
    assert sig2.action == "HOLD"


def test_ext002_exit_thresholds_configurable():
    trader = _engine_trader()
    engine = StrategyEngine(trader)
    cfg = StrategyConfig(enabled=True, mode="single", single_strategy="rsi_reversion",
                         exit_rsi_threshold=70.0)
    sig = engine.evaluate_exit("KRW-BTC", 100.0, {}, {"rsi": 60.0}, cfg)
    assert sig.action == "HOLD"
    sig2 = engine.evaluate_exit("KRW-BTC", 100.0, {}, {"rsi": 75.0}, cfg)
    assert sig2.action == "SELL"


def test_ext002_regime_gate_reason_names_adx():
    trader = _engine_trader()
    engine = StrategyEngine(trader)
    cfg = StrategyConfig(enabled=True, mode="single",
                         single_strategy="volatility_breakout")
    sig = engine.evaluate_entry("KRW-BTC", 100.0, {"target": 1.0, "ma5": 1.0},
                                {"adx": 5.0}, cfg)
    assert sig.action == "HOLD"
    assert any("ADX" in r for r in sig.reasons)


def test_ext003_drawdown_guard_prefers_daily_equity():
    # 자정 equity 1000만 기준 -6%면 차단되어야 한다 (로그인 잔고 2000만 기준이면 -3%로 통과).
    trader = _engine_trader(daily_start_equity_krw=10_000_000.0,
                            initial_balance=20_000_000.0,
                            total_realized_profit=-600_000.0)
    engine = StrategyEngine(trader)
    assert engine._pass_drawdown_guard() is False


def test_ext003_drawdown_guard_falls_back_to_initial():
    trader = _engine_trader(daily_start_equity_krw=0.0,
                            initial_balance=10_000_000.0,
                            total_realized_profit=-600_000.0)
    engine = StrategyEngine(trader)
    assert engine._pass_drawdown_guard() is False


def test_ext001_discord_send_is_nonblocking(monkeypatch):
    called = threading.Event()

    def slow_post(url, json=None, timeout=None):
        time.sleep(0.5)
        called.set()

        class Resp:
            status_code = 200

        return Resp()

    monkeypatch.setattr(notifiers_mod.requests, "post", slow_post)
    manager = notifiers_mod.UpbitNotificationManager()
    try:
        manager.configure_discord("https://discord.example/webhook",
                                  events=[notifiers_mod.EventType.BUY])
        discord = manager.discord
        assert discord is not None
        started = time.time()
        assert discord.send("hello") is True
        assert (time.time() - started) < 0.5
        assert called.wait(timeout=5)
    finally:
        manager.stop()


def test_ext001_reconfigure_stops_old_worker():
    manager = notifiers_mod.UpbitNotificationManager()
    try:
        manager.configure_discord("https://discord.example/a")
        first = manager.discord
        assert first is not None
        assert first._thread is not None and first._thread.is_alive()
        manager.configure_discord("https://discord.example/b")
        assert manager.discord is not first
        thread = first._thread
        assert thread is not None
        thread.join(timeout=5)
        assert not thread.is_alive()
    finally:
        manager.stop()


def test_ext004_preset_key_collision_gets_suffix():
    from upbit_autotrader.ui.dialog_fallbacks import (
        PresetManagerDialog as FallbackDialog,
    )
    from upbit_autotrader.ui.dialogs.preset import (
        PresetManagerDialog as V3Dialog,
    )

    for cls in (V3Dialog, FallbackDialog):
        dlg = cls.__new__(cls)
        dlg.presets = {"custom_a_b": {"name": "A B", "k": 1.0}}
        dlg.current_values = {"k": 2.0}
        assert dlg._unique_preset_key("a_b") == "custom_a_b_2"

        same = cls.__new__(cls)
        same.presets = {"custom_a_b": {"name": "A B", "k": 2.0}}
        same.current_values = {"k": 2.0}
        assert same._unique_preset_key("a_b") == "custom_a_b"


def test_ext005_app_log_uses_rotating_handler(tmp_path, monkeypatch):
    from upbit_autotrader.app import bootstrap_ops
    from upbit_autotrader.core.config import Config

    monkeypatch.setattr(Config, "LOG_DIR", str(tmp_path))
    stub = SimpleNamespace()
    bootstrap_ops.setup_logging(stub)
    kinds = [type(h).__name__ for h in stub.logger.handlers]
    assert "RotatingFileHandler" in kinds
    for h in stub.logger.handlers:
        try:
            h.close()
        except Exception:
            pass
    stub.logger.handlers.clear()


def test_ext005_lifecycle_jsonl_rotates(tmp_path, monkeypatch):
    from upbit_autotrader.controllers.trading_parts import lifecycle_ops
    from upbit_autotrader.core.config import Config

    target = tmp_path / "order_lifecycle.jsonl"
    target.write_text("x" * 100, encoding="utf-8")
    monkeypatch.setattr(Config, "ORDER_LIFECYCLE_LOG_FILE", str(target))
    monkeypatch.setattr(Config, "ORDER_LIFECYCLE_MAX_BYTES", 10)
    stub = SimpleNamespace(logger=None)
    lifecycle_ops._emit_order_lifecycle_event(stub, "test", ticker="KRW-BTC")
    assert (tmp_path / "order_lifecycle.jsonl.1").exists()
    lines = target.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["ticker"] == "KRW-BTC"


def test_ext006_backtest_report_states_assumptions(tmp_path):
    engine = UpbitBacktestEngine(initial_capital=1_000_000)
    result = BacktestResult(start_date="2024-01-01", end_date="2024-02-01",
                            initial_capital=1_000_000, final_capital=900_000)
    out = engine.generate_report(result, str(tmp_path / "report.html"))
    html = open(out, encoding="utf-8").read()
    assert "가정" in html
    assert "90%" in html


class _PaperHoldingsTrader(TraderBatchController):
    def __init__(self):
        self.upbit = SimpleNamespace(
            get_current_price=lambda markets: {"KRW-BTC": 100.0})
        self.universe = {}
        self.logger = SimpleNamespace(info=lambda *a: None)
        self._svc = SimpleNamespace(
            get_holdings=lambda: {"KRW-BTC": {"qty": 1.0, "avg_buy_price": 50.0}})

    def _is_paper_mode(self):
        return True

    def _ensure_paper_service_state(self):
        return self._svc


def test_ext007_paper_holdings_prefers_native_client():
    holdings = _PaperHoldingsTrader().get_account_holdings()
    assert len(holdings) == 1
    assert holdings[0]["current_price"] == 100.0


def test_ext008_failed_components_listed():
    snapshot = MarketRegimeSnapshot(
        local_breadth_score=60.0,
        btc_trend_vol_score=60.0,
        fear_greed_score=50.0,
        stale_components=["fear_greed"],
    )
    output = build_market_regime_output(snapshot)
    assert output.failed_components == ["fear_greed"]
    # 실패 소스는 점수에서 제외되고 폴백 표시만 남는다.
    assert output.details["fear_greed_score"] == 50.0
