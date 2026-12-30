"""
Native Upbit REST API client with JWT authentication and pocket-based rate limiting.
Follows the official Upbit Open API specifications (2026).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)



class UpbitMarketMixin:
    """Market data (ticker/orderbook/candles) responsibility (SRP)."""

    _request: Any

    def get_market_all(self, is_details: bool = False) -> List[Dict[str, Any]]:
        """GET /v1/market/all - 전체 종목 목록 조회."""
        params = {"isDetails": "true" if is_details else "false"}
        res = self._request("GET", "/v1/market/all", params=params, rate_group="quotation", auth=False)
        return list(res) if isinstance(res, list) else []

    #: /v1/ticker 호출 1회에 담는 최대 종목 수 (pyupbit의 200건 슬라이싱과 동일).
    TICKER_CHUNK_SIZE = 200

    def get_current_price(
        self,
        ticker_or_tickers: Union[str, List[str]],
    ) -> Union[float, Dict[str, float], None]:
        """GET /v1/ticker - 현재가 조회 (단일 티커 float 또는 멀티 티커 dict 반환)."""
        if not ticker_or_tickers:
            return None

        if isinstance(ticker_or_tickers, list):
            tickers = [str(t).strip() for t in ticker_or_tickers if str(t or "").strip()]
            is_single = len(ticker_or_tickers) == 1
        else:
            tickers = [str(ticker_or_tickers).strip()] if str(ticker_or_tickers or "").strip() else []
            is_single = True

        if not tickers:
            return None

        if is_single:
            tickers = tickers[:1]

        rows: List[Dict[str, Any]] = []
        for idx in range(0, len(tickers), self.TICKER_CHUNK_SIZE):
            chunk = ",".join(tickers[idx:idx + self.TICKER_CHUNK_SIZE])
            res = self._request(
                "GET",
                "/v1/ticker",
                params={"markets": chunk},
                rate_group="quotation_ticker",
                auth=False,
            )
            if isinstance(res, list):
                rows.extend(row for row in res if isinstance(row, dict))

        if not rows:
            return None

        if is_single and len(rows) == 1:
            try:
                return float(rows[0].get("trade_price", 0.0) or 0.0)
            except (TypeError, ValueError):
                return 0.0

        price_map: Dict[str, float] = {}
        for row in rows:
            market = str(row.get("market") or "")
            try:
                price_map[market] = float(row.get("trade_price", 0.0) or 0.0)
            except (TypeError, ValueError):
                price_map[market] = 0.0
        return price_map

    def get_orderbook(
        self,
        markets: Union[str, List[str]],
        count: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """GET /v1/orderbook - 호가 정보 조회 (2025-07-02 count 확장: 최대 30호가)."""
        if not markets:
            return []
        market_str = ",".join(markets) if isinstance(markets, list) else str(markets).strip()
        params: Dict[str, Any] = {"markets": market_str}
        if count is not None:
            params["count"] = max(1, min(30, int(count)))
        res = self._request("GET", "/v1/orderbook", params=params, rate_group="quotation_orderbook", auth=False)
        return list(res) if isinstance(res, list) else []

    def get_orderbook_instruments(
        self,
        markets: Optional[Union[str, List[str]]] = None,
    ) -> List[Dict[str, Any]]:
        """GET /v1/orderbook/instruments - 종목별 호가 정책 및 tick_size 조회."""
        params: Dict[str, Any] = {}
        if markets:
            params["markets"] = ",".join(markets) if isinstance(markets, list) else str(markets).strip()
        res = self._request("GET", "/v1/orderbook/instruments", params=params, rate_group="quotation_orderbook", auth=False)
        return list(res) if isinstance(res, list) else []

    def get_candles_seconds(
        self,
        market: str,
        count: int = 1,
        to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """GET /v1/candles/seconds - 초 캔들 조회 (최근 3개월, count 최대 200, 기본 1)."""
        params: Dict[str, Any] = {"market": str(market), "count": max(1, min(200, int(count)))}
        if to:
            params["to"] = str(to)
        res = self._request("GET", "/v1/candles/seconds", params=params, rate_group="quotation_candle", auth=False)
        return list(res) if isinstance(res, list) else []

    def get_candles_minutes(
        self,
        market: str,
        unit: int = 240,
        count: int = 200,
        to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """GET /v1/candles/minutes/{unit} - 분 캔들 조회."""
        valid_units = {1, 3, 5, 10, 15, 30, 60, 240}
        u = unit if unit in valid_units else 240
        params: Dict[str, Any] = {"market": str(market), "count": max(1, min(200, int(count)))}
        if to:
            params["to"] = str(to)
        res = self._request("GET", f"/v1/candles/minutes/{u}", params=params, rate_group="quotation_candle", auth=False)
        return list(res) if isinstance(res, list) else []

    def get_candles_days(
        self,
        market: str,
        count: int = 200,
        to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """GET /v1/candles/days - 일 캔들 조회."""
        params: Dict[str, Any] = {"market": str(market), "count": max(1, min(200, int(count)))}
        if to:
            params["to"] = str(to)
        res = self._request("GET", "/v1/candles/days", params=params, rate_group="quotation_candle", auth=False)
        return list(res) if isinstance(res, list) else []

    def get_candles_weeks(
        self,
        market: str,
        count: int = 200,
        to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """GET /v1/candles/weeks - 주 캔들 조회."""
        params: Dict[str, Any] = {"market": str(market), "count": max(1, min(200, int(count)))}
        if to:
            params["to"] = str(to)
        res = self._request("GET", "/v1/candles/weeks", params=params, rate_group="quotation_candle", auth=False)
        return list(res) if isinstance(res, list) else []

    def get_candles_months(
        self,
        market: str,
        count: int = 200,
        to: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """GET /v1/candles/months - 월 캔들 조회."""
        params: Dict[str, Any] = {"market": str(market), "count": max(1, min(200, int(count)))}
        if to:
            params["to"] = str(to)
        res = self._request("GET", "/v1/candles/months", params=params, rate_group="quotation_candle", auth=False)
        return list(res) if isinstance(res, list) else []

    def get_tickers(
        self,
        markets,
    ):
        """GET /v1/ticker - 종목 티커 상세 목록 조회 (등락률·고저가 포함, 증권앱 관심종목용).

        ``markets``가 200개를 넘으면 공식 제한에 맞춰 분할 조회한다
        (``get_current_price``와 동일한 청크 정책).
        """
        if not markets:
            return []
        if isinstance(markets, list):
            tickers = [str(t).strip() for t in markets if str(t or "").strip()]
        else:
            single = str(markets).strip()
            tickers = [single] if single else []
        if not tickers:
            return []
        rows: List[Dict[str, Any]] = []
        for idx in range(0, len(tickers), self.TICKER_CHUNK_SIZE):
            chunk = ",".join(tickers[idx:idx + self.TICKER_CHUNK_SIZE])
            res = self._request(
                "GET",
                "/v1/ticker",
                params={"markets": chunk},
                rate_group="quotation_ticker",
                auth=False,
            )
            if isinstance(res, list):
                rows.extend(row for row in res if isinstance(row, dict))
        return rows

    def get_tickers_by_quote(
        self,
        quote_currencies: Union[str, List[str]],
    ) -> List[Dict[str, Any]]:
        """GET /v1/ticker/all - 호가 통화 기준 티커 전체 조회 (예 "KRW,BTC")."""
        if not quote_currencies:
            return []
        if isinstance(quote_currencies, str):
            joined = quote_currencies.strip().upper()
        else:
            joined = ",".join(str(c).strip().upper() for c in quote_currencies if str(c or "").strip())
        if not joined:
            return []
        res = self._request(
            "GET",
            "/v1/ticker/all",
            params={"quote_currencies": joined},
            rate_group="quotation_ticker",
            auth=False,
        )
        return list(res) if isinstance(res, list) else []

    def get_recent_trades(
        self,
        market,
        count=20,
        to=None,
        cursor=None,
        days_ago=None,
    ):
        """GET /v1/trades/ticks - 최근 체결 내역 조회 (count 1~500)."""
        market_str = str(market or "").strip()
        if not market_str:
            return []
        params = {
            "market": market_str,
            "count": max(1, min(500, int(count))),
        }
        if to:
            params["to"] = str(to)
        if cursor:
            params["cursor"] = str(cursor)
        if days_ago is not None:
            params["daysAgo"] = max(0, min(7, int(days_ago)))
        res = self._request(
            "GET",
            "/v1/trades/ticks",
            params=params,
            rate_group="quotation",
            auth=False,
        )
        return list(res) if isinstance(res, list) else []

    #: 캔들 조회 1회에 요청하는 최대 개수 (업비트 제한 200, pyupbit도 동일).
    CANDLE_PAGE_SIZE = 200

    def get_ohlcv(
        self,
        ticker: str,
        interval: str = "day",
        count: int = 200,
        to: Optional[str] = None,
    ) -> Any:
        """
        Fetch OHLCV historical candle data as a pandas DataFrame.
        Compatible with pyupbit.get_ohlcv output format.

        ``count``가 200을 넘으면 ``to``를 과거로 이동하며 반복 조회한다
        (pyupbit.get_ohlcv의 페이지네이션과 동일). ``seconds`` 계열 interval은
        초 캔들로 조회한다.
        """
        import pandas as pd

        ticker_str = str(ticker or "").strip()
        if not ticker_str:
            return pd.DataFrame()

        try:
            total = max(1, int(count))
        except (TypeError, ValueError):
            total = 1

        interval_str = str(interval or "day").strip().lower()
        if interval_str in ("second", "seconds"):
            candle_kind = "seconds"
            candle_unit = 1
        elif interval_str.startswith("minute"):
            candle_kind = "minutes"
            try:
                candle_unit = int(interval_str.replace("minute", "") or 1)
            except ValueError:
                candle_unit = 1
        elif interval_str in ("week", "weeks"):
            candle_kind = "weeks"
            candle_unit = 1
        elif interval_str in ("month", "months"):
            candle_kind = "months"
            candle_unit = 1
        else:
            candle_kind = "days"
            candle_unit = 1

        def _fetch(market: str, count: int, to: Optional[str] = None) -> List[Dict[str, Any]]:
            if candle_kind == "seconds":
                return self.get_candles_seconds(market, count=count, to=to)
            if candle_kind == "minutes":
                return self.get_candles_minutes(market, unit=candle_unit, count=count, to=to)
            if candle_kind == "weeks":
                return self.get_candles_weeks(market, count=count, to=to)
            if candle_kind == "months":
                return self.get_candles_months(market, count=count, to=to)
            return self.get_candles_days(market, count=count, to=to)

        raw_candles: List[Dict[str, Any]] = []
        seen_dt_page: set = set()
        seen_to: set = set()
        remaining = total
        cur_to = str(to) if to else None
        while remaining > 0:
            query_count = min(self.CANDLE_PAGE_SIZE, remaining)
            batch = _fetch(ticker_str, count=query_count, to=cur_to) or []
            batch = [c for c in batch if isinstance(c, dict)]
            if not batch:
                break
            # 페이지 경계 중복(``to`` 경계 캔들 재포함)은 시각 기준으로 제거한다.
            added = 0
            for c in batch:
                key = c.get("candle_date_time_kst") or c.get("candle_date_time_utc")
                if not key or key in seen_dt_page:
                    continue
                seen_dt_page.add(key)
                raw_candles.append(c)
                added += 1
            remaining -= added
            if added == 0:
                break
            if len(batch) < query_count:
                break
            oldest = batch[-1]
            nxt = oldest.get("candle_date_time_utc") or oldest.get("candle_date_time_kst")
            # Upbit ``to`` 파라미터 형식(``yyyy-MM-dd HH:mm:ss``)에 맞춘다.
            nxt_str = str(nxt).replace("T", " ") if nxt else ""
            if not nxt_str or nxt_str in seen_to:
                break
            seen_to.add(nxt_str)
            cur_to = nxt_str

        if not raw_candles:
            return pd.DataFrame()

        records = []
        seen_dt: set = set()
        for c in reversed(raw_candles):
            dt_str = c.get("candle_date_time_kst") or c.get("candle_date_time_utc")
            if not dt_str or dt_str in seen_dt:
                continue
            seen_dt.add(dt_str)
            records.append({
                "datetime": dt_str,
                "open": float(c.get("opening_price", 0.0) or 0.0),
                "high": float(c.get("high_price", 0.0) or 0.0),
                "low": float(c.get("low_price", 0.0) or 0.0),
                "close": float(c.get("trade_price", 0.0) or 0.0),
                "volume": float(c.get("candle_acc_trade_volume", 0.0) or 0.0),
                "value": float(c.get("candle_acc_trade_price", 0.0) or 0.0),
            })

        if not records:
            return pd.DataFrame()

        df = pd.DataFrame(records)
        df["datetime"] = pd.to_datetime(df["datetime"])
        return df.set_index("datetime")
