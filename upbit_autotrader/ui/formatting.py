"""Display formatting shared by every page (no Qt imports).

KRW markets span nine orders of magnitude, so a fixed ``,.0f`` shows
low-priced coins as ``0``. Precision follows the Upbit tick table instead.
"""

from __future__ import annotations

import re
from typing import Any

EMPTY_TEXT = "-"

# (lower price bound, decimals), highest bound first.
_PRICE_DECIMALS = (
    (1000.0, 0),
    (100.0, 1),
    (10.0, 2),
    (1.0, 3),
    (0.1, 4),
    (0.01, 5),
    (0.001, 6),
    (0.0001, 7),
)

_EMOJI_RE = re.compile(
    "[\U0001f000-\U0001faff\u2600-\u27bf\u23e9-\u23fa\u2b00-\u2bff\ufe00-\ufe0f\u2139\u200d]+ ?"
)

REGIME_LABELS = {"defensive": "방어", "neutral": "중립", "risk_on": "위험 선호"}
SIDE_LABELS = {"BUY": "매수", "SELL": "매도"}


def _to_float(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def format_price(value: Any, empty: str = EMPTY_TEXT) -> str:
    """KRW price with tick-appropriate decimals; ``empty`` when not positive."""
    price = _to_float(value)
    if price <= 0:
        return empty
    for bound, decimals in _PRICE_DECIMALS:
        if price >= bound:
            return f"{price:,.{decimals}f}"
    return f"{price:,.8f}"


def format_quantity(value: Any) -> str:
    """Coin quantity with up to 8 decimals and no trailing zeros."""
    text = f"{_to_float(value):,.8f}"
    return text.rstrip("0").rstrip(".")


def format_regime_status(label: str, score: float, stale_count: int = 0) -> str:
    """Status-strip text for the market regime."""
    name = REGIME_LABELS.get(str(label), str(label))
    suffix = f" (지연 데이터 {stale_count}개)" if stale_count else ""
    return f"시장 레짐: {name} {score:.1f}{suffix}"


def strip_emoji(text: Any) -> str:
    """Drop pictographs; widget-visible strings carry text only."""
    return _EMOJI_RE.sub("", str(text))
