"""
Native Upbit REST API client with JWT authentication and pocket-based rate limiting.
Follows the official Upbit Open API specifications (2026).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)




class UpbitOrderCancelMixin:
    """Order cancel responsibility (SRP)."""

    _request: Any

    def cancel_and_new_order(
        self,
        prev_order_uuid: Optional[str] = None,
        prev_order_identifier: Optional[str] = None,
        new_ord_type: str = "limit",
        new_price: Optional[Union[float, str]] = None,
        new_volume: Optional[Union[float, str]] = None,
        new_time_in_force: Optional[str] = None,
        new_smp_type: Optional[str] = None,
        new_identifier: Optional[str] = None,
        new_post_only: bool = False,
    ) -> Dict[str, Any]:
        """POST /v1/orders/cancel_and_new - 원자적 취소 후 재주문 (2026 신규).

        2026-11-09 공지부터 ``new_smp_type``을 생략하면 서버가 ``cancel_maker``를
        기본 적용하므로, 기존 동작(SMP 미적용)을 유지하기 위해 미지정 시
        ``new_smp_type="none"``을 명시 전송한다. HTTP 200이라도 원주문이 먼저
        전부 체결되면 신규 주문이 생성되지 않을 수 있다(``new_order_uuid`` 없음).
        """
        if not prev_order_uuid and not prev_order_identifier:
            raise ValueError("Either prev_order_uuid or prev_order_identifier must be provided.")

        body: Dict[str, Any] = {
            "new_ord_type": str(new_ord_type).lower(),
        }
        if prev_order_uuid:
            body["prev_order_uuid"] = str(prev_order_uuid)
        elif prev_order_identifier:
            body["prev_order_identifier"] = str(prev_order_identifier)

        tif = str(new_time_in_force).lower() if new_time_in_force else None
        new_smp = str(new_smp_type).lower() if new_smp_type else None
        if new_post_only:
            if new_smp is not None and new_smp != "none":
                raise ValueError("new_post_only option cannot be used together with new_smp_type.")
            tif = "post_only"

        if new_price is not None:
            body["new_price"] = str(new_price)
        if new_volume is not None:
            body["new_volume"] = str(new_volume)
        if tif:
            body["new_time_in_force"] = tif
        # 2026-11-09 SMP 기본값 변경 대응: 미지정 시 "none"을 명시해 기존 동작 유지.
        body["new_smp_type"] = new_smp if new_smp else "none"
        if new_identifier:
            body["new_identifier"] = str(new_identifier)

        return self._request("POST", "/v1/orders/cancel_and_new", json_data=body, rate_group="order")

    def cancel_open_orders(
        self,
        cancel_side: Optional[str] = None,
        quote_currencies: Optional[Union[str, List[str]]] = None,
        pairs: Optional[Union[str, List[str]]] = None,
        excluded_pairs: Optional[Union[str, List[str]]] = None,
        count: Optional[int] = None,
        order_by: str = "desc",
    ) -> Dict[str, Any]:
        """DELETE /v1/orders/open - 체결 대기 주문 일괄 취소 (최대 300개, rate_group=order-cancel-all).

        공식 스펙에 따라 ``quote_currencies``/``pairs``/``excluded_pairs``는
        쉼표 연결 문자열(예 ``"KRW,BTC"``)로 전송한다. ``quote_currencies``와
        ``pairs``는 동시에 지정할 수 없으며, ``excluded_pairs``(최대 20개)는
        포함 조건보다 우선 적용된다. ``count`` 생략 시 서버 기본값 20이 적용된다.
        """
        params: Dict[str, Any] = {"order_by": order_by}
        if cancel_side:
            side = str(cancel_side).lower()
            if side not in ("all", "bid", "ask"):
                raise ValueError("cancel_side must be one of 'all', 'bid', 'ask'.")
            params["cancel_side"] = side
        if quote_currencies and pairs:
            raise ValueError("quote_currencies and pairs cannot be specified simultaneously.")
        if quote_currencies:
            joined = self._join_csv_param(quote_currencies, "quote_currencies")
            if joined:
                params["quote_currencies"] = joined
        elif pairs:
            joined = self._join_csv_param(pairs, "pairs", limit=20)
            if joined:
                params["pairs"] = joined
        if excluded_pairs:
            joined = self._join_csv_param(excluded_pairs, "excluded_pairs", limit=20)
            if joined:
                params["excluded_pairs"] = joined
        if count is not None:
            params["count"] = max(1, min(300, int(count)))

        return self._request("DELETE", "/v1/orders/open", params=params, rate_group="order-cancel-all")

    @staticmethod
    def _join_csv_param(
        value: Union[str, List[str]],
        name: str,
        limit: Optional[int] = None,
    ) -> str:
        """일괄 취소 API용 쉼표 연결 파라미터 생성 (공식 curl 스펙 형식)."""
        items = [value] if isinstance(value, str) else list(value or [])
        cleaned = [str(v).strip() for v in items if str(v or "").strip()]
        if limit is not None:
            cleaned = cleaned[: max(0, int(limit))]
        if not cleaned:
            raise ValueError(f"{name} must contain at least one non-empty value.")
        return ",".join(cleaned)

    def cancel_orders_by_uuids(
        self,
        uuids: Optional[List[str]] = None,
        identifiers: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """DELETE /v1/orders/uuids - 복수 주문 일괄 취소 (최대 20개).

        공식 예제(``/v1/orders/uuids?uuids[]=...``)대로 쿼리 파라미터로만
        전송한다. ``uuids``와 ``identifiers``는 동시에 지정할 수 없다.
        """
        if uuids and identifiers:
            raise ValueError("uuids and identifiers cannot be specified simultaneously.")
        params: Dict[str, Any] = {}
        if uuids:
            cleaned = [str(u).strip() for u in uuids if str(u or "").strip()]
            if len(cleaned) > 20:
                raise ValueError("uuids cannot exceed 20 items per request.")
            if cleaned:
                params["uuids[]"] = cleaned
        elif identifiers:
            cleaned = [str(i).strip() for i in identifiers if str(i or "").strip()]
            if len(cleaned) > 20:
                raise ValueError("identifiers cannot exceed 20 items per request.")
            if cleaned:
                params["identifiers[]"] = cleaned
        if not params:
            return []
        res = self._request("DELETE", "/v1/orders/uuids", params=params, rate_group="order")
        return list(res) if isinstance(res, list) else []

    def cancel_order(self, uuid_or_identifier: str) -> Optional[Dict[str, Any]]:
        """DELETE /v1/order - 주문 취소."""
        if not uuid_or_identifier:
            return None
        val = str(uuid_or_identifier).strip()
        params = {"uuid": val} if "-" in val and len(val) == 36 else {"identifier": val}
        return self._request("DELETE", "/v1/order", params=params, rate_group="order")
