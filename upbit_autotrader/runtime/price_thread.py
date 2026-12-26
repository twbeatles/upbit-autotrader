from __future__ import annotations

import logging
import threading
from typing import Any, Optional, cast

from PySide6.QtCore import QThread, Signal

from upbit_autotrader.core.config import Config
from upbit_autotrader.services.pyupbit_compat import pyupbit_fallback

try:
    import pyupbit
except ImportError:
    pyupbit = pyupbit_fallback


import time

from upbit_autotrader.services.upbit_websocket import UpbitWebSocketClient


class PriceUpdateThread(QThread):
    """Background thread for real-time price updates via WebSocket with REST polling fallback."""
    price_updated = Signal(dict)
    order_event_received = Signal(dict)
    asset_event_received = Signal(dict)
    announcement_event_received = Signal(dict)
    indicator_event_received = Signal(dict)
    indicator_signal_event_received = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.coin_list = []
        self.is_running = False
        self._stop_event = threading.Event()
        self._coins_lock = threading.Lock()
        self._last_ws_ts = 0.0
        self._ws_client: Optional[UpbitWebSocketClient] = None
        self._ws_info_client: Optional[UpbitWebSocketClient] = None

    def _on_ws_ticker(self, market: str, price: float, data: dict):
        self._last_ws_ts = time.time()
        self.price_updated.emit({market: price})

    def _on_ws_my_order(self, data: dict):
        # Emit Qt Signal for thread-safe cross-thread execution on main event loop
        self.order_event_received.emit(data)

    def _on_ws_my_asset(self, data: dict):
        # Emit Qt Signal for real-time asset balance updates
        self.asset_event_received.emit(data)

    def _on_ws_announcement(self, data: dict):
        # Emit Qt Signal for real-time Upbit notice/maintenance/trade announcements
        self.announcement_event_received.emit(data)

    def _on_ws_indicator(self, data: dict):
        # Emit Qt Signal for technical indicator values (candle-close cadence)
        self.indicator_event_received.emit(data)

    def _on_ws_indicator_signal(self, data: dict):
        # Emit Qt Signal for indicator trigger (false -> true) events
        self.indicator_signal_event_received.emit(data)

    def _indicator_subscriptions(self) -> list:
        subs = list(getattr(Config, "DEFAULT_WS_INDICATOR_SUBSCRIPTIONS", None) or [])
        return [dict(s) for s in subs if isinstance(s, dict)]

    def set_coins(self, coins):
        with self._coins_lock:
            self.coin_list = list(coins or [])
        if self._ws_client is not None:
            self._ws_client.set_markets(self.coin_list)

    def run(self):
        self._stop_event.clear()
        self.is_running = True

        # Initialize and start WebSocket if available
        parent = self.parent()
        access_key = ""
        secret_key = ""
        upbit_inst = getattr(parent, "upbit", None) if parent is not None else None
        if upbit_inst is not None:
            access_key = getattr(upbit_inst, "access_key", "") or ""
            secret_key = getattr(upbit_inst, "secret_key", "") or ""

        with self._coins_lock:
            coins = list(self.coin_list)

        try:
            self._ws_client = UpbitWebSocketClient(
                access_key=access_key,
                secret_key=secret_key,
                markets=coins,
                on_ticker=self._on_ws_ticker,
                on_my_order=self._on_ws_my_order,
                on_my_asset=self._on_ws_my_asset,
                on_announcement=self._on_ws_announcement,
            )
            self._ws_client.start()
        except Exception as e:
            logging.warning(f"WebSocket client init failed, using REST only: {e}")
            self._ws_client = None

        # 기술적 지표는 /private이 아닌 /info 엔드포인트 규격이므로 별도 연결한다.
        # 구독이 없으면(기본값) 연결하지 않는다. 국내/글로벌 모두 Private 동시
        # 연결 제한(계정당 5개) 이내인 2번째 연결이다.
        try:
            indicator_subs = self._indicator_subscriptions()
            if indicator_subs and access_key and secret_key:
                self._ws_info_client = UpbitWebSocketClient(
                    access_key=access_key,
                    secret_key=secret_key,
                    markets=[],
                    ws_url=UpbitWebSocketClient.INFO_URL,
                    on_indicator=self._on_ws_indicator,
                    on_indicator_signal=self._on_ws_indicator_signal,
                    indicator_subscriptions=indicator_subs,
                )
                self._ws_info_client.start()
        except Exception as e:
            logging.warning(f"Indicator WebSocket client init failed: {e}")
            self._ws_info_client = None

        while not self._stop_event.is_set():
            with self._coins_lock:
                coins = list(self.coin_list)
            if not coins:
                break

            # If WebSocket hasn't received data in the last 4 seconds, fallback to REST
            now_ts = time.time()
            ws_active = bool(self._ws_client and self._ws_client.is_connected() and (now_ts - self._last_ws_ts) < 4.0)

            if not ws_active:
                try:
                    ticker_arg = coins if len(coins) > 1 else coins[0]
                    prices = None
                    if upbit_inst is not None and hasattr(upbit_inst, "get_current_price") and callable(getattr(upbit_inst, "get_current_price")):  # noqa: B009 -- pyupbit/fallback compat probe; guarded direct call below
                        try:
                            prices = upbit_inst.get_current_price(ticker_arg)
                        except Exception:
                            prices = None
                    if prices is None and pyupbit is not None and pyupbit is not pyupbit_fallback:
                        prices = cast(Any, pyupbit).get_current_price(ticker_arg)

                    if prices:
                        payload = prices if isinstance(prices, dict) else {coins[0]: prices}
                        self.price_updated.emit(payload)
                except Exception as e:
                    logging.warning(f"price fetch failed: {e}")

            if self._stop_event.wait(Config.PRICE_UPDATE_INTERVAL):
                break

        if self._ws_client is not None:
            try:
                self._ws_client.stop()
            except Exception:
                pass
            self._ws_client = None
        if self._ws_info_client is not None:
            try:
                self._ws_info_client.stop()
            except Exception:
                pass
            self._ws_info_client = None

        self.is_running = False

    def stop(self):
        self.is_running = False
        self._stop_event.set()
        # ISSUE-010: 지표 전용 2번째 연결도 함께 닫는다. run() 말미 정리에만
        # 맡기면 재시작 대기 중 좀비 소켓이 남아 연결 수 제한을 갉아먹는다.
        for client_attr in ("_ws_client", "_ws_info_client"):
            client = getattr(self, client_attr, None)
            if client is not None:
                try:
                    client.stop()
                except Exception:
                    pass

