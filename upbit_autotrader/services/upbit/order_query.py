"""
Native Upbit REST API client with JWT authentication and pocket-based rate limiting.
Follows the official Upbit Open API specifications (2026).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)




class UpbitOrderQueryMixin:
    """Order query responsibility (SRP)."""

    _request: Any

    def get_order(self, uuid_or_identifier: str) -> Optional[Dict[str, Any]]:
        """GET /v1/order - 단건 개별 주문 상세 조회 (uuid 또는 identifier 지원)."""
        if not uuid_or_identifier:
            return None
        val = str(uuid_or_identifier).strip()
        params = {"uuid": val} if "-" in val and len(val) == 36 else {"identifier": val}
        return self._request("GET", "/v1/order", params=params, rate_group="exchange")

    def get_orders_by_uuids(
        self,
        uuids: Optional[List[str]] = None,
        identifiers: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """GET /v1/orders/uuids - 복수 주문 일괄 조회 (최대 100개, uuids[] 또는 identifiers[] 사용)."""
        if uuids and identifiers:
            raise ValueError("uuids and identifiers cannot be specified simultaneously.")
        params: Dict[str, Any] = {}
        if uuids:
            cleaned = [str(u).strip() for u in uuids if str(u or "").strip()]
            if len(cleaned) > 100:
                raise ValueError("uuids cannot exceed 100 items per request.")
            if cleaned:
                params["uuids[]"] = cleaned
        elif identifiers:
            cleaned = [str(i).strip() for i in identifiers if str(i or "").strip()]
            if len(cleaned) > 100:
                raise ValueError("identifiers cannot exceed 100 items per request.")
            if cleaned:
                params["identifiers[]"] = cleaned
        if not params:
            return []
        res = self._request("GET", "/v1/orders/uuids", params=params, rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    def get_open_orders(
        self,
        market: Optional[str] = None,
        state: Optional[str] = "wait",
        states: Optional[List[str]] = None,
        page: int = 1,
        limit: int = 100,
        order_by: str = "desc",
    ) -> List[Dict[str, Any]]:
        """GET /v1/orders/open - 체결 대기 주문 목록 조회 (페이지당 최대 100개).

        공식 스펙은 ``state``(단건)와 ``states[]``(복수, 예 ``["wait", "watch"]``)를
        동시에 지정할 수 없게 한다. 둘 다 생략하면 대기+예약 전체를 조회한다.
        """
        if state and states:
            raise ValueError("state and states cannot be specified simultaneously.")
        params: Dict[str, Any] = {
            "page": max(1, int(page)),
            "limit": max(1, min(100, int(limit))),
            "order_by": order_by,
        }
        if market:
            params["market"] = str(market)
        if state:
            params["state"] = str(state)
        elif states:
            cleaned = [str(s).strip() for s in states if str(s or "").strip()]
            if not cleaned:
                raise ValueError("states must contain at least one non-empty value.")
            params["states[]"] = cleaned
        res = self._request("GET", "/v1/orders/open", params=params, rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    def get_closed_orders(
        self,
        market: Optional[str] = None,
        state: Optional[str] = None,
        states: Optional[List[str]] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 100,
        order_by: str = "desc",
        cursor: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """GET /v1/orders/closed - 종료 주문(체결/취소) 목록 조회.

        조회 기간은 최대 7일, ``limit``은 최대 1000이다. ``state``(단건)와
        ``states``(배열, 예 ``["done", "cancel"]``)는 동시에 지정할 수 없으며,
        둘 다 생략하면 ``done``/``cancel`` 전체를 조회한다. 대량 조회 시
        ``cursor``로 다음 페이지를 이어받는다.
        """
        if state and states:
            raise ValueError("state and states cannot be specified simultaneously.")
        params: Dict[str, Any] = {
            "limit": max(1, min(1000, int(limit))),
            "order_by": order_by,
        }
        if market:
            params["market"] = str(market)
        if state:
            params["state"] = str(state)
        elif states:
            cleaned = [str(s).strip() for s in states if str(s or "").strip()]
            if not cleaned:
                raise ValueError("states must contain at least one non-empty value.")
            params["states[]"] = cleaned
        if start_time:
            params["start_time"] = str(start_time)
        if end_time:
            params["end_time"] = str(end_time)
        if cursor:
            params["cursor"] = str(cursor)
        res = self._request("GET", "/v1/orders/closed", params=params, rate_group="exchange")
        return list(res) if isinstance(res, list) else []
