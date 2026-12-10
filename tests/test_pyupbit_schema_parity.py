"""pyupbit 전면 활용 점검(2026-12-10) 후속: 스키마 패리티와 신규 동작 테스트.

네트워크 없이 ``UpbitRestClient._request``와 fetcher 주입만으로 검증한다.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch

import pandas as pd
import pytest

from upbit_autotrader.backtesting.engine import UpbitBacktestEngine
from upbit_autotrader.indicators.facade import UpbitAdvancedIndicators
from upbit_autotrader.services.upbit_client import UpbitRestClient


def _client() -> UpbitRestClient:
    return UpbitRestClient(access_key="acc", secret_key="sec")


def _candle(offset_min: int) -> dict:
    ts = datetime(2024, 1, 10, 9, 0, 0) - timedelta(minutes=offset_min)
    stamp = ts.strftime("%Y-%m-%dT%H:%M:%S")
    return {
        "candle_date_time_kst": stamp,
        "candle_date_time_utc": stamp,
        "opening_price": 100.0 + offset_min,
        "high_price": 101.0 + offset_min,
        "low_price": 99.0 + offset_min,
        "trade_price": 100.5 + offset_min,
        "candle_acc_trade_volume": 10.0,
        "candle_acc_trade_price": 1000.0,
    }


def _page(start: int, n: int) -> list:
    """최신 캔들 우선(newest-first) 페이지 생성."""
    return [_candle(start + j) for j in range(n)]


# --- get_ohlcv: 단일 페이지 스키마 -------------------------------------------

def test_get_ohlcv_single_page_schema_and_order():
    client = _client()
    with patch.object(client, "_request", return_value=_page(0, 10)) as m:
        df = client.get_ohlcv("KRW-BTC", interval="day", count=10)
    assert list(df.columns) == ["open", "high", "low", "close", "volume", "value"]
    assert len(df) == 10
    assert bool(df.index.is_monotonic_increasing)
    args, kwargs = m.call_args
    assert args == ("GET", "/v1/candles/days")
    assert kwargs["params"] == {"market": "KRW-BTC", "count": 10}
    assert "to" not in kwargs["params"]


def test_get_ohlcv_seconds_interval_routes_to_seconds_candles():
    client = _client()
    with patch.object(client, "_request", return_value=_page(0, 3)) as m:
        df = client.get_ohlcv("KRW-BTC", interval="seconds", count=3)
    assert len(df) == 3
    args, _ = m.call_args
    assert args == ("GET", "/v1/candles/seconds")


# --- get_ohlcv: 200건 초과 페이지네이션 --------------------------------------

def test_get_ohlcv_paginates_over_200_with_dedupe():
    client = _client()
    page1 = _page(0, 200)
    # 두 번째 페이지는 경계 캔들 1건을 중복 포함한다 (to 경계 재조회 상황 재현).
    page2 = [page1[-1]] + _page(200, 49)
    page3 = _page(249, 1)
    with patch.object(client, "_request", side_effect=[page1, page2, page3]) as m:
        df = client.get_ohlcv("KRW-BTC", interval="day", count=250)
    assert m.call_count == 3
    assert len(df) == 250
    assert bool(df.index.is_monotonic_increasing)
    assert df.index.is_unique
    # 두 번째 호출의 to는 첫 페이지 가장 오래된 캔들의 UTC 시각(공백 형식)이다.
    _, kwargs2 = m.call_args_list[1]
    expected_to = page1[-1]["candle_date_time_utc"].replace("T", " ")
    assert kwargs2["params"]["to"] == expected_to
    assert kwargs2["params"]["count"] == 50


def test_get_ohlcv_stops_on_short_last_page():
    client = _client()
    with patch.object(client, "_request", return_value=_page(0, 100)) as m:
        df = client.get_ohlcv("KRW-BTC", interval="day", count=500)
    assert m.call_count == 1
    assert len(df) == 100


# --- get_current_price: 단일/복수 분기와 200개 분할 ----------------------------

def test_get_current_price_splits_large_universe():
    client = _client()
    tickers = [f"KRW-T{i:03d}" for i in range(201)]
    first = [{"market": t, "trade_price": 100.0} for t in tickers[:200]]
    second = [{"market": tickers[200], "trade_price": 200.0}]
    with patch.object(client, "_request", side_effect=[first, second]) as m:
        prices = client.get_current_price(tickers)
    assert m.call_count == 2
    assert isinstance(prices, dict)
    assert len(prices) == 201
    assert prices[tickers[200]] == 200.0
    _, kwargs1 = m.call_args_list[0]
    assert len(kwargs1["params"]["markets"].split(",")) == 200


def test_get_current_price_single_forms_still_float():
    client = _client()
    row = [{"market": "KRW-BTC", "trade_price": 95000000.0}]
    with patch.object(client, "_request", return_value=row):
        assert client.get_current_price("KRW-BTC") == 95000000.0
        assert client.get_current_price(["KRW-BTC"]) == 95000000.0
    with patch.object(client, "_request", return_value=[]):
        assert client.get_current_price("KRW-BTC") is None


# --- account 집계 헬퍼 -------------------------------------------------------

_BALANCES = [
    {"currency": "KRW", "balance": "1000000.0", "locked": "0.0", "avg_buy_price": "0"},
    {"currency": "BTC", "balance": "0.5", "locked": "0.1", "avg_buy_price": "90000000"},
    {"currency": "ETH", "balance": "2.0", "locked": "0.0", "avg_buy_price": "4000000"},
]


def test_account_aggregation_helpers():
    client = _client()
    with patch.object(client, "get_balances", return_value=_BALANCES):
        assert client.get_avg_buy_price("KRW-BTC") == 90000000.0
        assert client.get_avg_buy_price("KRW-XRP") == 0.0
        assert client.get_balance_t("KRW-BTC") == pytest.approx(0.6)
        assert client.get_amount("KRW-BTC") == pytest.approx(90000000.0 * 0.6)
        assert client.get_amount("ALL") == pytest.approx(90000000.0 * 0.6 + 4000000.0 * 2.0)


# --- backtesting 엔진: fetcher 주입과 스키마 정규화 ----------------------------

def _pyupbit_shaped_df(n: int = 60) -> pd.DataFrame:
    idx = pd.date_range("2024-01-01", periods=n, freq="D")
    return pd.DataFrame(
        {
            "open": [100.0 + i for i in range(n)],
            "high": [102.0 + i for i in range(n)],
            "low": [99.0 + i for i in range(n)],
            "close": [101.0 + i for i in range(n)],
            "volume": [10.0] * n,
            "value": [1000.0] * n,
        },
        index=idx,
    )


def test_backtest_engine_normalizes_pyupbit_schema():
    engine = UpbitBacktestEngine(ohlcv_fetcher=lambda ticker, interval="day", count=200: _pyupbit_shaped_df())
    df = engine.get_historical_data("KRW-BTC")
    assert list(df.columns) == ["datetime", "open", "high", "low", "close", "volume", "value"]
    assert len(df) == 60


def test_backtest_engine_runs_with_injected_fetcher():
    def _strat(df, i):
        if i == 30:
            return "BUY"
        if i == 40:
            return "SELL"
        return "HOLD"

    engine = UpbitBacktestEngine(ohlcv_fetcher=lambda ticker, interval="day", count=200: _pyupbit_shaped_df())
    result = engine.run_backtest("KRW-BTC", _strat)
    assert result.total_trades == 1
    assert result.final_capital != engine.initial_capital


def test_backtest_engine_handles_fetcher_failure():
    engine = UpbitBacktestEngine(ohlcv_fetcher=lambda *a, **k: None)
    assert engine.get_historical_data("KRW-BTC").empty
    result = engine.run_backtest("KRW-BTC", lambda df, i: "BUY")
    assert result.total_trades == 0
    assert result.final_capital == engine.initial_capital

    def _boom(ticker, interval="day", count=200):
        raise RuntimeError("offline")

    engine2 = UpbitBacktestEngine(ohlcv_fetcher=_boom)
    assert engine2.get_historical_data("KRW-BTC").empty


# --- 지표 facade: fetcher 주입 -------------------------------------------------

def test_indicator_facade_uses_injected_fetcher():
    df = _pyupbit_shaped_df()
    ind = UpbitAdvancedIndicators(ohlcv_fetcher=lambda ticker, interval="day", count=100: df)
    out = ind.get_ohlcv("KRW-BTC")
    assert out is df
    assert ind.calculate_williams_r("KRW-BTC") is not None


def test_indicator_facade_none_becomes_empty_frame():
    ind = UpbitAdvancedIndicators(ohlcv_fetcher=lambda *a, **k: None)
    out = ind.get_ohlcv("KRW-BTC")
    assert isinstance(out, pd.DataFrame)
    assert out.empty
    assert ind.calculate_williams_r("KRW-BTC") is None
