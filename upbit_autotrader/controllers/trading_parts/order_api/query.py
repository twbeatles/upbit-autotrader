from __future__ import annotations

from upbit_autotrader.services.pyupbit_compat import pyupbit_fallback

try:
    import pyupbit
except ImportError:
    pyupbit = pyupbit_fallback

from .retry import _safe_log_order_error, api_call_with_retry


def _filter_supported_kwargs(fn, kwargs):
    """구형 duck-typed 클라이언트(pyupbit·테스트 더블) 호환용 kw 필터."""
    try:
        import inspect

        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return dict(kwargs)
    params = sig.parameters
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return dict(kwargs)
    return {k: v for k, v in kwargs.items() if k in params}


def _api_get_order(self, uuid):
    if not uuid:
        return None
    if self._is_paper_mode():
        svc = self._ensure_paper_service_state()
        if svc is None:
            return None
        return svc.get_order(uuid)
    if not getattr(self, "upbit", None):
        return None
    try:
        return api_call_with_retry(
            self,
            self.upbit.get_order,
            uuid,
            operation_name=f"get_order:{uuid}",
            rate_group="exchange_default",
        )
    except Exception as e:
        _safe_log_order_error(self, uuid, f"주문 상태 조회 실패 ({uuid}): {e}")
        return None


def _api_get_balance(self, currency="KRW"):
    if self._is_paper_mode():
        svc = self._ensure_paper_service_state()
        if svc is None:
            return None
        if str(currency or "").upper() == "KRW":
            return float(svc.get_krw_balance())
        return 0.0
    if not getattr(self, "upbit", None):
        return None
    try:
        return api_call_with_retry(
            self,
            self.upbit.get_balance,
            currency,
            operation_name=f"get_balance:{currency}",
            rate_group="exchange_default",
        )
    except Exception:
        return None


def _api_get_balances(self):
    if self._is_paper_mode():
        svc = self._ensure_paper_service_state()
        if svc is None:
            return []
        holdings = svc.get_holdings()
        result = [{"currency": "KRW", "balance": str(svc.get_krw_balance())}]
        for ticker, item in holdings.items():
            result.append(
                {
                    "currency": str(ticker).replace("KRW-", ""),
                    "balance": str(item.get("qty", 0.0)),
                    "avg_buy_price": str(item.get("avg_buy_price", 0.0)),
                }
            )
        return result
    if not getattr(self, "upbit", None):
        return []
    try:
        return list(
            api_call_with_retry(
                self,
                self.upbit.get_balances,
                operation_name="get_balances",
                rate_group="exchange_default",
            )
            or []
        )
    except Exception:
        return []


def _api_get_orders_by_uuids(self, uuids=None, identifiers=None):
    """GET /v1/orders/uuids - 복수 주문 일괄 조회."""
    if not getattr(self, "upbit", None):
        return []
    fn = getattr(self.upbit, "get_orders_by_uuids", None)
    if not callable(fn):
        return []
    try:
        return list(
            api_call_with_retry(
                self,
                fn,
                uuids=uuids,
                identifiers=identifiers,
                operation_name="get_orders_by_uuids",
                rate_group="exchange_default",
            )
            or []
        )
    except Exception as e:
        if hasattr(self, "logger"):
            self.logger.warning(f"복수 주문 조회 실패: {e}")
        return []


def _api_get_open_orders(self, market=None, state="wait", states=None):
    """GET /v1/orders/open - 미체결 주문 목록 조회 (state/states[] 상호 배타)."""
    if not getattr(self, "upbit", None):
        return []
    fn = getattr(self.upbit, "get_open_orders", None)
    if not callable(fn):
        return []
    try:
        kwargs = {"market": market, "state": state}
        if states is not None:
            kwargs["states"] = states
        return list(
            api_call_with_retry(
                self,
                fn,
                **_filter_supported_kwargs(fn, kwargs),
                operation_name="get_open_orders",
                rate_group="exchange_default",
            )
            or []
        )
    except Exception as e:
        if hasattr(self, "logger"):
            self.logger.warning(f"미체결 주문 조회 실패: {e}")
        return []


def _api_get_closed_orders(self, market=None, limit=100, cursor=None, state=None, states=None):
    """GET /v1/orders/closed - 종료 주문 목록 조회 (cursor 페이지네이션 지원)."""
    if not getattr(self, "upbit", None):
        return []
    fn = getattr(self.upbit, "get_closed_orders", None)
    if not callable(fn):
        return []
    try:
        kwargs = {"market": market, "limit": limit}
        if cursor is not None:
            kwargs["cursor"] = cursor
        if state is not None:
            kwargs["state"] = state
        if states is not None:
            kwargs["states"] = states
        return list(
            api_call_with_retry(
                self,
                fn,
                **_filter_supported_kwargs(fn, kwargs),
                operation_name="get_closed_orders",
                rate_group="exchange_default",
            )
            or []
        )
    except Exception as e:
        if hasattr(self, "logger"):
            self.logger.warning(f"종료 주문 조회 실패: {e}")
        return []


def _safe_get_order(self, uuid):
    return _api_get_order(self, uuid)
