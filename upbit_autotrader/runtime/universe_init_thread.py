"""ISSUE-011: 시작 시 유니버스 초기화 네트워크 워커 스레드.

``start_trading``의 종목별 목표가/MA/현재가 조회는 네트워크 I/O라 UI 스레드에서
돌리면 창이 멈춘다. 이 모듈은 그 조회만 워커 스레드에서 수행하고, 행 생성 같은
위젯 작업은 ``coin_ready``/``coin_failed``/``progress`` 시그널을 경유해 UI 스레드
슬롯에서 처리한다. 워커에 넘기는 값은 전부 일반 데이터와 순수 조회 콜러블이며,
위젯(``spin_*``/``combo_*`` 등) 읽기는 호출 전에 UI 스레드에서 스냅샷한다.
가격 스레드보다 먼저 끝나므로 REST 클라이언트 동시 사용도 없다.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QThread, Signal


class UniverseInitThread(QThread):
    """종목 초기화 데이터를 백그라운드에서 수집하는 1회성 스레드."""

    coin_ready = Signal(dict)
    coin_failed = Signal(str, str)
    progress = Signal(int, int)
    init_finished = Signal()

    def __init__(
        self,
        coins: List[str],
        holdings: Dict[str, Dict[str, Any]],
        candle_interval: str,
        target_price_fn: Callable[[str, str], Optional[float]],
        ma_fn: Callable[[str, str], Optional[float]],
        current_price_fn: Callable[[str], Any],
        parent=None,
    ):
        super().__init__(parent)
        self._coins = list(coins or [])
        self._holdings = dict(holdings or {})
        self._candle_interval = str(candle_interval or "")
        self._target_price_fn = target_price_fn
        self._ma_fn = ma_fn
        self._current_price_fn = current_price_fn
        self._stop_requested = False

    def request_stop(self):
        self._stop_requested = True

    def run(self):
        total = len(self._coins)
        for idx, coin in enumerate(self._coins, 1):
            if self._stop_requested:
                break
            try:
                payload = self._load_one(coin)
            except Exception as exc:
                self.coin_failed.emit(str(coin), str(exc)[:200])
                self.progress.emit(idx, total)
                continue
            if payload is None:
                self.coin_failed.emit(str(coin), "데이터 조회 실패")
            else:
                self.coin_ready.emit(payload)
            self.progress.emit(idx, total)
        self.init_finished.emit()

    def _load_one(self, coin: str) -> Optional[Dict[str, Any]]:
        target = self._target_price_fn(coin, self._candle_interval)
        ma5 = self._ma_fn(coin, self._candle_interval)
        holding = dict(self._holdings.get(coin, {}) or {})
        holding_qty = float(holding.get("qty", 0.0) or 0.0)
        if target is None or ma5 is None:
            if holding_qty > 0:
                target = float(target or 0.0)
                ma5 = float(ma5 or 0.0)
            else:
                return None
        current = float(holding.get("current_price", 0.0) or 0.0)
        if current <= 0:
            fetched = self._current_price_fn(coin)
            if isinstance(fetched, dict):
                fetched = fetched.get(coin)
            try:
                current = float(fetched or 0.0)
            except (TypeError, ValueError):
                current = 0.0
        return {
            "ticker": str(coin),
            "target": float(target or 0.0),
            "ma5": float(ma5 or 0.0),
            "current_price": float(current or 0.0),
            "holding_qty": float(holding_qty),
            "buy_price": float(holding.get("buy_price", 0.0) or 0.0),
            "value": float(holding.get("value", 0.0) or 0.0),
        }
