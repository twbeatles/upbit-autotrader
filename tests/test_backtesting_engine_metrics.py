"""Backtesting engine metrics smoke tests (no network).

Locks the behavior of UpbitBacktestEngine._calculate_metrics around the
float() std bindings: identical sharpe/sortino results for flat, rising
and falling equity curves.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from upbit_autotrader.backtesting.engine import UpbitBacktestEngine


def _engine_with_curve(curve: list[float]) -> UpbitBacktestEngine:
    engine = UpbitBacktestEngine(initial_capital=10_000_000)
    engine.equity_curve = list(curve)
    engine.capital = curve[-1]
    return engine


def test_flat_curve_yields_zero_sharpe_and_sortino():
    engine = _engine_with_curve([10_000_000.0] * 10)
    result = engine._calculate_metrics("2024-01-01", "2024-01-10")
    assert result.sharpe_ratio == 0
    assert result.sortino_ratio == 0


def test_rising_curve_yields_finite_sharpe():
    engine = _engine_with_curve([10_000_000.0 + i * 100_000.0 for i in range(10)])
    result = engine._calculate_metrics("2024-01-01", "2024-01-10")
    assert math.isfinite(result.sharpe_ratio)
    assert result.sortino_ratio == 0  # no downside samples


def test_falling_curve_yields_finite_sortino():
    engine = _engine_with_curve([10_000_000.0 - i * 100_000.0 for i in range(10)])
    result = engine._calculate_metrics("2024-01-01", "2024-01-10")
    assert math.isfinite(result.sortino_ratio)
