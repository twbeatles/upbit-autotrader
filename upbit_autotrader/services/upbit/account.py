"""
Native Upbit REST API client with JWT authentication and pocket-based rate limiting.
Follows the official Upbit Open API specifications (2026).
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger(__name__)



class UpbitAccountMixin:
    """Account/balance/chance responsibility (SRP)."""

    _request: Any

    def get_balances(self) -> List[Dict[str, Any]]:
        """GET /v1/accounts - 전체 계좌 잔고 목록 조회."""
        res = self._request("GET", "/v1/accounts", rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    def get_balance(self, currency: str = "KRW") -> Optional[float]:
        """특정 통화의 주문 가능 잔고 float 반환 (pyupbit 호환)."""
        target = str(currency or "KRW").upper().replace("KRW-", "")
        balances = self.get_balances()
        for item in balances:
            if str(item.get("currency", "")).upper() == target:
                try:
                    return float(item.get("balance", 0.0) or 0.0)
                except (TypeError, ValueError):
                    return 0.0
        return 0.0

    def get_avg_buy_price(self, currency: str = "KRW") -> float:
        """특정 통화의 매수평균가 조회 (pyupbit.get_avg_buy_price 호환).

        ``get_balances`` 1회 조회 뒤 메모리에서 집계하므로 추가 API 호출이 없다.
        """
        target = str(currency or "KRW").upper().replace("KRW-", "")
        for item in self.get_balances():
            if str(item.get("currency", "")).upper() == target:
                try:
                    return float(item.get("avg_buy_price", 0.0) or 0.0)
                except (TypeError, ValueError):
                    return 0.0
        return 0.0

    def get_amount(self, ticker: str = "KRW") -> float:
        """특정 통화의 매수금액(평균매수가 x 보유수량) 조회 (pyupbit.get_amount 호환).

        ``ticker``가 ``"ALL"``이면 원화 제외 전 종목 합계를 반환한다.
        잠금(locked) 수량은 포함한다.
        """
        code = str(ticker or "KRW").upper().replace("KRW-", "")
        total = 0.0
        for item in self.get_balances():
            currency = str(item.get("currency", "")).upper()
            if currency == "KRW":
                continue
            try:
                avg = float(item.get("avg_buy_price", 0.0) or 0.0)
                balance = float(item.get("balance", 0.0) or 0.0)
                locked = float(item.get("locked", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if code == "ALL" or currency == code:
                total += avg * (balance + locked)
                if currency == code:
                    break
        return total

    def get_balance_t(self, currency: str = "KRW") -> float:
        """특정 통화의 총 잔고(balance + locked) 조회 (pyupbit.get_balance_t 호환)."""
        target = str(currency or "KRW").upper().replace("KRW-", "")
        for item in self.get_balances():
            if str(item.get("currency", "")).upper() == target:
                try:
                    balance = float(item.get("balance", 0.0) or 0.0)
                    locked = float(item.get("locked", 0.0) or 0.0)
                except (TypeError, ValueError):
                    return 0.0
                return balance + locked
        return 0.0

    def get_chance(self, ticker_or_market: str) -> Optional[Dict[str, Any]]:
        """GET /v1/orders/chance?market={market} - 주문 가능 정보 및 수수료 조회."""
        market = str(ticker_or_market or "").strip()
        if not market:
            return None
        return self._request("GET", "/v1/orders/chance", params={"market": market}, rate_group="exchange")

    def get_pockets(self) -> List[Dict[str, Any]]:
        """GET /v1/pockets - 전체 포켓(메인 및 서브포켓) 목록 조회 (2026 포켓 API)."""
        res = self._request("GET", "/v1/pockets", rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    def get_sub_pocket_balance(self, pocket_id: str) -> List[Dict[str, Any]]:
        """GET /v1/pockets/{pocket_id}/balance - 특정 서브포켓 잔고 조회 (2026 포켓 API)."""
        if not pocket_id:
            return []
        res = self._request("GET", f"/v1/pockets/{pocket_id}/balance", rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    def list_pocket_api_keys(self) -> List[Dict[str, Any]]:
        """GET /v1/pockets/api_keys - 포켓별 API Key 목록 조회 (포켓관리 권한 필요)."""
        res = self._request("GET", "/v1/pockets/api_keys", rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    def list_api_keys(self) -> List[Dict[str, Any]]:
        """GET /v1/api_keys - API Key 목록 조회 (Access Key 식별자·만료일, 시크릿 미포함)."""
        res = self._request("GET", "/v1/api_keys", rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    @staticmethod
    def _validate_transfer_identifier(identifier: Optional[str]) -> Optional[str]:
        """포켓 이전용 identifier 검증: 1~64자 영숫자·언더스코어·점·하이픈."""
        if identifier is None:
            return None
        text = str(identifier).strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", text):
            raise ValueError("identifier must be 1-64 chars of [A-Za-z0-9_.-].")
        return text

    def universal_transfer(
        self,
        to: str,
        currency: str,
        amount: Union[float, str],
        from_pocket: Optional[str] = None,
        identifier: Optional[str] = None,
    ) -> Dict[str, Any]:
        """POST /v1/pockets/universal_transfers - 메인포켓 자산 이전.

        메인포켓 발급 API Key(포켓관리 권한) 전용. ``from`` 생략 시 요청 키의
        포켓이 기본값이다. 동일 포켓 간 이전(``from == to``)은 거부된다.
        """
        dest = str(to or "").strip()
        if not dest:
            raise ValueError("to (destination pocket UUID) is required.")
        src = str(from_pocket or "").strip() or None
        if src and src == dest:
            raise ValueError("from and to pockets must be different.")
        cur = str(currency or "").upper().replace("KRW-", "").strip()
        if not cur:
            raise ValueError("currency is required.")
        body: Dict[str, Any] = {"to": dest, "currency": cur, "amount": str(amount)}
        if src:
            body["from"] = src
        ident = self._validate_transfer_identifier(identifier)
        if ident:
            body["identifier"] = ident
        return self._request("POST", "/v1/pockets/universal_transfers", json_data=body, rate_group="exchange")

    def list_universal_transfers(
        self,
        from_pocket: Optional[str] = None,
        to: Optional[str] = None,
        states: Optional[List[str]] = None,
        uuids: Optional[List[str]] = None,
        identifiers: Optional[List[str]] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        currency: Optional[str] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """GET /v1/pockets/universal_transfers - 메인포켓 자산 이전 내역 조회 (최대 7일)."""
        params = self._transfer_history_params(
            from_pocket=from_pocket, to=to, states=states, uuids=uuids,
            identifiers=identifiers, start_time=start_time, end_time=end_time,
            currency=currency, limit=limit,
        )
        res = self._request("GET", "/v1/pockets/universal_transfers", params=params, rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    def sub_pocket_transfer(
        self,
        currency: str,
        amount: Union[float, str],
        to: Optional[str] = None,
        identifier: Optional[str] = None,
    ) -> Dict[str, Any]:
        """POST /v1/pockets/transfers - 서브포켓 자산 이전.

        서브포켓 발급 API Key(자산이전 권한) 전용. ``to`` 생략 시 메인포켓으로
        이전된다.
        """
        cur = str(currency or "").upper().replace("KRW-", "").strip()
        if not cur:
            raise ValueError("currency is required.")
        body: Dict[str, Any] = {"currency": cur, "amount": str(amount)}
        if to:
            body["to"] = str(to).strip()
        ident = self._validate_transfer_identifier(identifier)
        if ident:
            body["identifier"] = ident
        return self._request("POST", "/v1/pockets/transfers", json_data=body, rate_group="exchange")

    def list_sub_pocket_transfers(
        self,
        from_pocket: Optional[str] = None,
        to: Optional[str] = None,
        states: Optional[List[str]] = None,
        uuids: Optional[List[str]] = None,
        identifiers: Optional[List[str]] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        currency: Optional[str] = None,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """GET /v1/pockets/transfers - 서브포켓 자산 이전 내역 조회 (최대 7일)."""
        params = self._transfer_history_params(
            from_pocket=from_pocket, to=to, states=states, uuids=uuids,
            identifiers=identifiers, start_time=start_time, end_time=end_time,
            currency=currency, limit=limit,
        )
        res = self._request("GET", "/v1/pockets/transfers", params=params, rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    @staticmethod
    def _transfer_history_params(
        from_pocket: Optional[str] = None,
        to: Optional[str] = None,
        states: Optional[List[str]] = None,
        uuids: Optional[List[str]] = None,
        identifiers: Optional[List[str]] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        currency: Optional[str] = None,
        limit: int = 20,
    ) -> Dict[str, Any]:
        """포켓 이전 내역 조회 공통 쿼리 파라미터 (uuids/identifiers 최대 20개, limit 최대 100)."""
        params: Dict[str, Any] = {"limit": max(1, min(100, int(limit)))}
        if from_pocket:
            params["from"] = str(from_pocket).strip()
        if to:
            params["to"] = str(to).strip()
        if states:
            cleaned = [str(s).strip() for s in states if str(s or "").strip()]
            if not cleaned:
                raise ValueError("states must contain at least one non-empty value.")
            params["states[]"] = cleaned
        for key, values in (("uuids[]", uuids), ("identifiers[]", identifiers)):
            if values:
                cleaned = [str(v).strip() for v in values if str(v or "").strip()][:20]
                if not cleaned:
                    raise ValueError(f"{key} must contain at least one non-empty value.")
                params[key] = cleaned
        if start_time:
            params["start_time"] = str(start_time)
        if end_time:
            params["end_time"] = str(end_time)
        if currency:
            params["currency"] = str(currency).upper().replace("KRW-", "").strip()
        return params

    @staticmethod
    def _deposit_history_params(
        currency: Optional[str] = None,
        state: Optional[str] = None,
        uuids: Optional[List[str]] = None,
        txids: Optional[List[str]] = None,
        limit: int = 100,
        page: int = 1,
        order_by: str = "desc",
    ) -> Dict[str, Any]:
        """입출금 목록 조회 공통 쿼리 (공식 스펙: state·uuids[]·txids[] 지원).

        2026-12-21부터 입금 조회 응답에 ``state_reason``·``required_action``이
        추가되고, 2027-01-14부터 ``SCREENING``·``WAITING_REFUND`` 상태가
        추가되므로 상태 필터는 원문 그대로 전달한다.
        """
        params: Dict[str, Any] = {
            "limit": max(1, min(100, int(limit))),
            "page": max(1, int(page)),
            "order_by": str(order_by or "desc").lower(),
        }
        if currency:
            params["currency"] = str(currency).upper().replace("KRW-", "").strip() or None
            if not params["currency"]:
                params.pop("currency")
        if state:
            params["state"] = str(state).strip()
        for key, values in (("uuids[]", uuids), ("txids[]", txids)):
            if values:
                cleaned = [str(v).strip() for v in values if str(v or "").strip()]
                if cleaned:
                    params[key] = cleaned
        return params

    def get_deposits(
        self,
        currency: Optional[str] = None,
        state: Optional[str] = None,
        uuids: Optional[List[str]] = None,
        txids: Optional[List[str]] = None,
        limit: int = 100,
        page: int = 1,
        order_by: str = "desc",
    ) -> List[Dict[str, Any]]:
        """GET /v1/deposits - 입금 목록 조회 (읽기 전용)."""
        params = self._deposit_history_params(
            currency=currency, state=state, uuids=uuids, txids=txids,
            limit=limit, page=page, order_by=order_by,
        )
        res = self._request("GET", "/v1/deposits", params=params, rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    def get_withdraws(
        self,
        currency: Optional[str] = None,
        state: Optional[str] = None,
        uuids: Optional[List[str]] = None,
        txids: Optional[List[str]] = None,
        limit: int = 100,
        page: int = 1,
        order_by: str = "desc",
    ) -> List[Dict[str, Any]]:
        """GET /v1/withdraws - 출금 목록 조회 (읽기 전용, 자동 출금 없음)."""
        params = self._deposit_history_params(
            currency=currency, state=state, uuids=uuids, txids=txids,
            limit=limit, page=page, order_by=order_by,
        )
        res = self._request("GET", "/v1/withdraws", params=params, rate_group="exchange")
        return list(res) if isinstance(res, list) else []

    def get_withdraw_chance(self, currency: str) -> Optional[Dict[str, Any]]:
        """GET /v1/withdraws/chance?currency={currency} - 출금 가능 정보 조회."""
        cur = str(currency or "").upper().replace("KRW-", "").strip()
        if not cur:
            return None
        return self._request(
            "GET", "/v1/withdraws/chance", params={"currency": cur}, rate_group="exchange"
        )

    def get_deposit_address(
        self, currency: str, net_type: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """GET /v1/deposits/coin_address - 개별 입금 주소 조회 (읽기 전용).

        공식 스펙 경로(``/v1/deposits/coin_address``)를 사용한다. 기존에
        사용하던 ``/v1/deposit/address``는 문서에 없는 경로라 404가 발생한다.
        ``net_type``(예 ``BTC``)을 주면 해당 네트워크 주소를 조회한다.
        """
        cur = str(currency or "").upper().replace("KRW-", "").strip()
        if not cur:
            return None
        params: Dict[str, Any] = {"currency": cur}
        if net_type:
            params["net_type"] = str(net_type).strip()
        return self._request(
            "GET", "/v1/deposits/coin_address", params=params, rate_group="exchange"
        )

    def get_deposit_addresses(
        self, currency: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """GET /v1/deposits/coin_addresses - 전체 입금 주소 목록 조회 (읽기 전용)."""
        params: Dict[str, Any] = {}
        if currency:
            cur = str(currency).upper().replace("KRW-", "").strip()
            if cur:
                params["currency"] = cur
        res = self._request(
            "GET", "/v1/deposits/coin_addresses", params=params or None, rate_group="exchange"
        )
        return list(res) if isinstance(res, list) else []
