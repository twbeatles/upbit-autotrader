"""
Upbit WebSocket client supporting both Public (ticker) and Private (myOrder, myAsset) streams.
"""

from __future__ import annotations

import datetime
import json
import logging
import threading
import uuid
from typing import Any, Callable, Dict, List, Optional

import jwt

from upbit_autotrader.core.config import Config

logger = logging.getLogger(__name__)

try:
    import websocket
except ImportError:
    websocket = None


class UpbitWebSocketClient:
    """
    WebSocket client for Upbit real-time market data and private order events.
    """

    PUBLIC_URL = "wss://api.upbit.com/websocket/v1"
    PRIVATE_URL = "wss://api.upbit.com/websocket/v1/private"
    # 2026-09-23 추가: 기술적 지표(indicator/indicator_signal) 전용 Private 엔드포인트.
    # JWT 인증이 필요하며 별도 API Key 권한(scope)은 불필요하다.
    INFO_URL = "wss://api.upbit.com/websocket/v1/info"
    # Private WebSocket 동시 연결 제한 (2026-11-10 글로벌 공지: 계정당 5개,
    # 국내도 "많은 연결 유지 시 신규 연결 거절" 안내). 1개 연결 재사용 권장.
    MAX_PRIVATE_CONNECTIONS = 5
    # 기술적 지표 지원 범위 (국내 공지 2026-09-23): KRW 마켓, 5m/15m/60m/240m/1d.
    VALID_INDICATOR_TIMEFRAMES = ("5m", "15m", "60m", "240m", "1d")
    # 캔들 WS 지원 범위 (공식 스펙: 1s + 1m/3m/5m/10m/15m/30m/60m/240m, 2025-05-12 확장).
    VALID_CANDLE_UNITS = ("1s", "1m", "3m", "5m", "10m", "15m", "30m", "60m", "240m")

    def __init__(
        self,
        access_key: str = "",
        secret_key: str = "",
        markets: Optional[List[str]] = None,
        on_ticker: Optional[Callable[[str, float, Dict[str, Any]], None]] = None,
        on_my_order: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_my_asset: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_trade: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_orderbook: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_announcement: Optional[Callable[[Dict[str, Any]], None]] = None,
        announcement_categories: Optional[List[str]] = None,
        on_indicator: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_indicator_signal: Optional[Callable[[Dict[str, Any]], None]] = None,
        indicator_subscriptions: Optional[List[Dict[str, Any]]] = None,
        on_candle: Optional[Callable[[Dict[str, Any]], None]] = None,
        candle_subscriptions: Optional[List[Dict[str, Any]]] = None,
        ws_url: Optional[str] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ):
        self.access_key = str(access_key or "").strip()
        self.secret_key = str(secret_key or "").strip()
        self.markets = list(markets or [])
        self.on_ticker = on_ticker
        self.on_my_order = on_my_order
        self.on_my_asset = on_my_asset
        self.on_trade = on_trade
        self.on_orderbook = on_orderbook
        self.on_announcement = on_announcement
        self.announcement_categories = list(announcement_categories if announcement_categories is not None else getattr(Config, "DEFAULT_WS_ANNOUNCEMENT_CATEGORIES", ["trade", "notice", "maintenance"]))
        self.on_indicator = on_indicator
        self.on_indicator_signal = on_indicator_signal
        self.indicator_subscriptions = [dict(s) for s in (indicator_subscriptions or [])]
        self.on_candle = on_candle
        self.candle_subscriptions = [dict(s) for s in (candle_subscriptions or [])]
        self.ws_url = str(ws_url or "").strip() or None
        self.on_error = on_error

        self._ws: Optional[Any] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._is_connected = False
        self._lock = threading.Lock()

    def set_markets(self, markets: List[str]) -> None:
        with self._lock:
            self.markets = list(markets or [])
        if self._is_connected and self._ws:
            try:
                self._send_subscribe()
            except Exception as e:
                logger.warning(f"WebSocket resubscribe failed: {e}")

    def is_connected(self) -> bool:
        return self._is_connected

    def _generate_jwt_token(self) -> str:
        payload = {
            "access_key": self.access_key,
            "nonce": str(uuid.uuid4()),
            "timestamp": int(datetime.datetime.now(tz=datetime.timezone.utc).timestamp() * 1000),
        }
        token = jwt.encode(payload, self.secret_key, algorithm="HS256")
        if isinstance(token, bytes):
            token = token.decode("utf-8")
        return f"Bearer {token}"

    def _get_subscribe_payload(self) -> str:
        ticket = f"agy-{uuid.uuid4().hex[:12]}"
        with self._lock:
            codes = list(self.markets) if self.markets else ["KRW-BTC"]

        fields: List[Dict[str, Any]] = [{"ticket": ticket}]

        # Ticker subscription
        fields.append({"type": "ticker", "codes": codes})
        if self.on_trade is not None:
            fields.append({"type": "trade", "codes": codes})
        if self.on_orderbook is not None:
            fields.append({"type": "orderbook", "codes": codes})
        for sub in self.candle_subscriptions:
            fields.append(self._build_candle_field(sub, default_codes=codes))
        if self.on_candle is not None and not self.candle_subscriptions:
            fields.append({"type": "candle.1m", "codes": codes})

        # Private streams if keys available
        if self.access_key and self.secret_key:
            fields.append({"type": "myOrder", "codes": codes})
            fields.append({"type": "myAsset"})
            if self.on_announcement is not None:
                ann_field: Dict[str, Any] = {"type": "announcement", "include_body": False}
                if self.announcement_categories:
                    ann_field["categories"] = self.announcement_categories
                fields.append(ann_field)
            for sub in self.indicator_subscriptions:
                fields.append(self._build_indicator_field(sub))

        fields.append({"format": "DEFAULT"})
        return json.dumps(fields)

    @classmethod
    def _build_candle_field(cls, sub: Dict[str, Any], default_codes: Optional[List[str]] = None) -> Dict[str, Any]:
        """캔들 구독 필드 생성 (candle.{unit}, 공개 엔드포인트용)."""
        unit = str(sub.get("unit", "")).strip()
        if not unit and isinstance(sub.get("type"), str):
            raw_type = str(sub.get("type")).strip()
            if raw_type.startswith("candle."):
                unit = raw_type.split(".", 1)[1]
        if unit not in cls.VALID_CANDLE_UNITS:
            raise ValueError(
                f"Unsupported candle unit {unit!r}. Supported: {list(cls.VALID_CANDLE_UNITS)}."
            )
        codes = sub.get("codes")
        if isinstance(codes, str):
            codes = [codes]
        codes = [str(c).strip() for c in (codes or default_codes or []) if str(c or "").strip()]
        if not codes:
            raise ValueError("candle subscription requires at least one market code.")
        field: Dict[str, Any] = {"type": f"candle.{unit}", "codes": codes}
        for opt_key in ("is_only_snapshot", "is_only_realtime"):
            if opt_key in sub:
                field[opt_key] = bool(sub[opt_key])
        return field

    @classmethod
    def _build_indicator_field(cls, sub: Dict[str, Any]) -> Dict[str, Any]:
        """기술적 지표 구독 필드 생성 (indicator/indicator_signal, /info 엔드포인트용)."""
        kind = str(sub.get("kind", "indicator")).strip() or "indicator"
        if kind not in ("indicator", "indicator_signal"):
            raise ValueError("indicator subscription kind must be 'indicator' or 'indicator_signal'.")
        codes = sub.get("codes")
        if isinstance(codes, str):
            codes = [codes]
        codes = [str(c).strip() for c in (codes or []) if str(c or "").strip()]
        if not codes:
            raise ValueError("indicator subscription requires at least one market code.")
        timeframe = str(sub.get("timeframe", "")).strip()
        if timeframe not in cls.VALID_INDICATOR_TIMEFRAMES:
            raise ValueError(
                f"Unsupported indicator timeframe {timeframe!r}. "
                f"Supported: {list(cls.VALID_INDICATOR_TIMEFRAMES)}."
            )
        indicators = sub.get("indicators")
        if not isinstance(indicators, list) or not indicators:
            raise ValueError("indicator subscription requires a non-empty 'indicators' list.")
        return {
            "type": kind,
            "codes": codes,
            "timeframe": timeframe,
            "indicators": indicators,
        }

    def _send_subscribe(self) -> None:
        if self._ws:
            payload = self._get_subscribe_payload()
            self._ws.send(payload)

    def list_subscriptions(self) -> None:
        """LIST_SUBSCRIPTIONS 요청 전송 (현재 연결의 구독 스트림 목록 조회)."""
        if self._ws:
            ticket = f"agy-{uuid.uuid4().hex[:12]}"
            self._ws.send(json.dumps([{"ticket": ticket}, {"method": "LIST_SUBSCRIPTIONS"}]))

    def start(self) -> None:
        if websocket is None:
            logger.warning("websocket-client library is not installed.")
            return

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="UpbitWebSocketThread")
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._is_connected = False
        ws = self._ws
        if ws is not None:
            try:
                setattr(ws, "keep_running", False)  # noqa: B010 -- websocket object carries dynamic attrs
                ws.close()
            except Exception:
                pass
        if self._thread and self._thread.is_alive() and threading.current_thread() != self._thread:
            self._thread.join(timeout=0.1)

    def _run_loop(self) -> None:
        backoff = 1.0
        while not self._stop_event.is_set():
            try:
                if websocket is None:
                    break
                is_private = bool(self.access_key and self.secret_key)
                if self.ws_url:
                    url = self.ws_url
                elif self.indicator_subscriptions and not (
                    self.on_my_order or self.on_my_asset or self.on_announcement
                ):
                    # 지표 전용 구독만 있으면 /info 엔드포인트로 연결한다.
                    url = self.INFO_URL
                else:
                    url = self.PRIVATE_URL if is_private else self.PUBLIC_URL
                headers = []
                if is_private:
                    headers.append(f"Authorization: {self._generate_jwt_token()}")

                self._ws = websocket.WebSocketApp(
                    url,
                    header=headers,
                    on_open=self._on_open,
                    on_message=self._on_message,
                    on_error=self._on_ws_error,
                    on_close=self._on_close,
                )
                self._ws.run_forever(ping_interval=60, ping_timeout=10)
            except Exception as exc:
                if self.on_error:
                    self.on_error(exc)
                logger.warning(f"WebSocket loop error: {exc}")

            if self._stop_event.is_set() or self._stop_event.wait(backoff):
                break

            backoff = min(30.0, backoff * 1.5)

    def _on_open(self, ws: Any) -> None:
        self._is_connected = True
        try:
            self._send_subscribe()
            logger.info("Upbit WebSocket connected and subscribed.")
        except Exception as e:
            logger.warning(f"WebSocket subscription error on open: {e}")

    def _on_message(self, ws: Any, message: Any) -> None:
        try:
            if isinstance(message, bytes):
                text = message.decode("utf-8")
            else:
                text = str(message)
            data = json.loads(text)
        except Exception:
            return

        if not isinstance(data, dict):
            return

        # 2026-11-16 공지: 오류 식별은 error.name 기준 (WebSocket 포함).
        if "error" in data and "type" not in data:
            err = data.get("error", {})
            if isinstance(err, dict):
                err_name = err.get("name", "WsError")
                err_msg = err.get("message", "")
                exc = RuntimeError(f"Upbit WS error ({err_name}): {err_msg}")
                logger.warning(str(exc))
                if self.on_error:
                    try:
                        self.on_error(exc)
                    except Exception:
                        pass
            return

        msg_type = str(data.get("type", "")).lower()
        if msg_type == "ticker":
            market = str(data.get("code", "")).strip()
            price = float(data.get("trade_price", 0.0) or 0.0)
            if market and price > 0 and self.on_ticker:
                try:
                    self.on_ticker(market, price, data)
                except Exception as e:
                    logger.warning(f"Error in on_ticker callback: {e}")
        elif msg_type == "myorder":
            if self.on_my_order:
                try:
                    self.on_my_order(data)
                except Exception as e:
                    logger.warning(f"Error in on_my_order callback: {e}")
        elif msg_type == "trade":
            if self.on_trade:
                try:
                    self.on_trade(data)
                except Exception as e:
                    logger.warning(f"Error in on_trade callback: {e}")
        elif msg_type == "orderbook":
            if self.on_orderbook:
                try:
                    self.on_orderbook(data)
                except Exception as e:
                    logger.warning(f"Error in on_orderbook callback: {e}")
        elif msg_type == "myasset":
            if self.on_my_asset:
                try:
                    self.on_my_asset(data)
                except Exception as e:
                    logger.warning(f"Error in on_my_asset callback: {e}")
        elif msg_type == "announcement":
            if self.on_announcement:
                try:
                    self.on_announcement(data)
                except Exception as e:
                    logger.warning(f"Error in on_announcement callback: {e}")
        elif msg_type == "indicator":
            if self.on_indicator:
                try:
                    self.on_indicator(data)
                except Exception as e:
                    logger.warning(f"Error in on_indicator callback: {e}")
        elif msg_type == "indicator_signal":
            if self.on_indicator_signal:
                try:
                    self.on_indicator_signal(data)
                except Exception as e:
                    logger.warning(f"Error in on_indicator_signal callback: {e}")
        elif msg_type.startswith("candle."):
            if self.on_candle:
                try:
                    self.on_candle(data)
                except Exception as e:
                    logger.warning(f"Error in on_candle callback: {e}")

    def _on_ws_error(self, ws: Any, error: Any) -> None:
        self._is_connected = False
        if isinstance(error, Exception) and self.on_error:
            self.on_error(error)

    def _on_close(self, ws: Any, close_status_code: Any, close_msg: Any) -> None:
        self._is_connected = False
