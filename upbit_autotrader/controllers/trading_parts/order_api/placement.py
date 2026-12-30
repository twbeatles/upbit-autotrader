from __future__ import annotations

import uuid
from typing import Any

from upbit_autotrader.services.pyupbit_compat import pyupbit_fallback

try:
    import pyupbit
except ImportError:
    pyupbit = pyupbit_fallback

from .retry import api_call_with_retry


def _fn_supports_kw(fn, name):
    try:
        import inspect

        return str(name) in inspect.signature(fn).parameters
    except Exception:
        return False


def _host_is_paper_mode(host) -> bool:
    fn = getattr(host, "_is_paper_mode", None)
    if not callable(fn):
        return False
    try:
        return bool(fn())
    except Exception:
        return False


def _find_order_by_identifier(self, identifier):
    """Confirm-first 조회: 응답 유실 시 identifier로 거래소 주문을 찾는다."""
    identifier = str(identifier or "").strip()
    if not identifier or _host_is_paper_mode(self):
        return None
    getter = getattr(self, "_api_get_orders_by_uuids", None)
    if callable(getter):
        try:
            rows: Any = getter(identifiers=[identifier])
        except Exception:
            rows = None
        if isinstance(rows, (list, tuple)):
            for row in rows:
                if isinstance(row, dict) and row.get("uuid"):
                    return row
            return None
    open_getter = getattr(self, "_api_get_open_orders", None)
    if callable(open_getter):
        try:
            rows: Any = open_getter() or []
        except Exception:
            return None
        for row in rows:
            if isinstance(row, dict) and str(row.get("identifier") or "") == identifier and row.get("uuid"):
                return row
    return None


def _create_order_confirm_first(self, attempt_fn, identifier, operation_name=""):
    """주문 생성 1회 시도 후 uuid 없으면 확인 우선(ISSUE-009).

    paper 모드는 로컬 체결이라 확인 절차 없이 바로 호출한다.
    live는 응답 유실 시 재발행이 아니라 identifier 조회를 먼저 하고,
    없을 때만 같은 identifier로 1회 재발행한다(멱등).
    """
    if _host_is_paper_mode(self):
        return attempt_fn()
    try:
        result = attempt_fn()
        first_failed = False
    except Exception:
        result = None
        first_failed = True
    if isinstance(result, dict) and result.get("uuid"):
        return result
    found = _find_order_by_identifier(self, identifier) if identifier else None
    if isinstance(found, dict) and found.get("uuid"):
        if hasattr(self, "log"):
            try:
                self.log(f"[{operation_name}] 응답 유실 주문을 확인으로 복구했습니다.")
            except Exception:
                pass
        return found
    if first_failed or result is None:
        return attempt_fn()
    return result


def _recover_uncertain_order(
    self,
    ticker,
    *,
    side,
    identifier,
    session_id=0,
    source="",
    reserved_krw=0.0,
    reason="order_exception",
):
    """발주 예외 후 고아 주문 회수(ISSUE-002).

    응답 유실로 예외가 올랐어도 거래소가 주문을 접수했을 수 있으므로,
    pending을 바로 지우지 않고 identifier로 거래소를 먼저 조회한다.
    주문이 있으면 pending을 유지해 리컨실에 맡기고 True를,
    없으면 수동검토큐에 등록하고 False를 반환한다.
    paper 모드에서는 거래소 고아가 생기지 않아 False를 반환한다.
    """
    if _host_is_paper_mode(self):
        return False
    found = _find_order_by_identifier(self, identifier) if identifier else None
    if isinstance(found, dict) and found.get("uuid"):
        try:
            self.order_service.mark_pending(
                ticker,
                side,
                str(found.get("uuid")),
                session_id=int(session_id or 0),
                source=str(source or ""),
                reserved_krw=float(reserved_krw or 0.0),
                identifier=str(identifier or ""),
            )
            transition = getattr(self, "_transition_pending", None)
            if callable(transition):
                transition(ticker, "wait", reason="uncertain_order_recovered", side=side)
            dirty = getattr(self, "_mark_reconciliation_dirty", None)
            if callable(dirty):
                dirty()
            log = getattr(self, "log", None)
            if callable(log):
                log(f"[{ticker}] 예외 후 거래소 주문 확인됨(identifier 매칭), 추적을 계속합니다.")
        except Exception:
            pass
        return True
    register = getattr(self, "_register_manual_review", None)
    if callable(register):
        try:
            register(
                ticker,
                "",
                reason=str(reason or "uncertain_order"),
                order=None,
                extra={"side": str(side or ""), "identifier": str(identifier or "")},
            )
        except Exception:
            pass
    return False


def _place_buy_order(self, ticker, krw_amount, session_id=0, source="auto_buy", identifier=""):
    client_id = str(identifier or f"buy-{uuid.uuid4().hex[:16]}")
    if self._is_paper_mode():
        svc = self._ensure_paper_service_state()
        self._seed_paper_balance_once()
        if svc is None:
            return False, None, "paper service unavailable"
        market_price = self._resolve_market_price(ticker)
        ok, result, err_msg = svc.place_buy_market(ticker, krw_amount, market_price)
        if ok and result and "uuid" in result:
            self.order_service.mark_pending(
                ticker,
                "BUY",
                result["uuid"],
                session_id=session_id,
                source=source,
                reserved_krw=krw_amount,
                identifier=client_id,
            )
            self._transition_pending(ticker, "wait", reason="buy_order_submitted", side="BUY")
            self._mark_reconciliation_dirty()
        return ok, result, err_msg
    if self.order_service.has_pending(ticker, side="BUY"):
        pending = self.order_service.get_pending(ticker, side="BUY")
        return False, None, f"이미 {pending['side']} 주문이 대기 중입니다."
    result = self._api_buy_market_order(ticker, krw_amount, identifier=client_id)
    if result and "uuid" in result:
        self.order_service.mark_pending(
            ticker,
            "BUY",
            result["uuid"],
            session_id=session_id,
            source=source,
            reserved_krw=krw_amount,
            identifier=client_id,
        )
        self._transition_pending(ticker, "wait", reason="buy_order_submitted", side="BUY")
        self._mark_reconciliation_dirty()
        return True, result, ""
    return False, result, "매수 주문 응답이 비정상입니다."


def _place_sell_order(self, ticker, qty, side="SELL", session_id=0, source="auto_sell", identifier=""):
    client_id = str(identifier or f"sell-{uuid.uuid4().hex[:16]}")
    if self._is_paper_mode():
        svc = self._ensure_paper_service_state()
        if svc is None:
            return False, None, "paper service unavailable"
        market_price = self._resolve_market_price(ticker)
        ok, result, err_msg = svc.place_sell_market(ticker, qty, market_price)
        if ok and result and "uuid" in result:
            self.order_service.mark_pending(
                ticker,
                side,
                result["uuid"],
                session_id=session_id,
                source=source,
                identifier=client_id,
            )
            self._transition_pending(ticker, "wait", reason="sell_order_submitted", side="SELL")
            self._mark_reconciliation_dirty()
        return ok, result, err_msg
    if self.order_service.has_pending(ticker, side="SELL"):
        pending = self.order_service.get_pending(ticker, side="SELL")
        return False, None, f"이미 {pending['side']} 주문이 대기 중입니다."
    result = self._api_sell_market_order(ticker, qty, identifier=client_id)
    if result and "uuid" in result:
        self.order_service.mark_pending(
            ticker,
            side,
            result["uuid"],
            session_id=session_id,
            source=source,
            identifier=client_id,
        )
        self._transition_pending(ticker, "wait", reason="sell_order_submitted", side="SELL")
        self._mark_reconciliation_dirty()
        return True, result, ""
    return False, result, "매도 주문 응답이 비정상입니다."


def _place_best_buy_order(self, ticker, krw_amount, time_in_force="ioc", session_id=0, source="auto_buy", identifier=""):
    """최유리 지정가 매수 발주."""
    client_id = str(identifier or f"best-buy-{uuid.uuid4().hex[:16]}")
    if self._is_paper_mode():
        return _place_buy_order(self, ticker, krw_amount, session_id=session_id, source=source, identifier=client_id)
    if self.order_service.has_pending(ticker, side="BUY"):
        pending = self.order_service.get_pending(ticker, side="BUY")
        return False, None, f"이미 {pending['side']} 주문이 대기 중입니다."

    fn = getattr(getattr(self, "upbit", None), "buy_best_order", None)
    if not callable(fn):
        # Fallback to market buy
        return _place_buy_order(self, ticker, krw_amount, session_id=session_id, source=source, identifier=client_id)

    def _attempt_best_buy():
        return api_call_with_retry(
            self,
            fn,
            ticker,
            krw_amount,
            identifier=client_id,
            time_in_force=time_in_force,
            operation_name=f"buy_best_order:{ticker}",
            rate_group="order",
            max_retries=1,
        )

    result = _create_order_confirm_first(self, _attempt_best_buy, client_id, operation_name=f"buy_best_order:{ticker}")
    if result and "uuid" in result:
        self.order_service.mark_pending(
            ticker,
            "BUY",
            result["uuid"],
            session_id=session_id,
            source=source,
            reserved_krw=krw_amount,
            identifier=client_id,
        )
        self._transition_pending(ticker, "wait", reason="best_buy_order_submitted", side="BUY")
        self._mark_reconciliation_dirty()
        return True, result, ""
    return False, result, "최유리 매수 주문 응답이 비정상입니다."


def _place_best_sell_order(self, ticker, qty, time_in_force="ioc", side="SELL", session_id=0, source="auto_sell", identifier=""):
    """최유리 지정가 매도 발주."""
    client_id = str(identifier or f"best-sell-{uuid.uuid4().hex[:16]}")
    if self._is_paper_mode():
        return _place_sell_order(self, ticker, qty, side=side, session_id=session_id, source=source, identifier=client_id)
    if self.order_service.has_pending(ticker, side="SELL"):
        pending = self.order_service.get_pending(ticker, side="SELL")
        return False, None, f"이미 {pending['side']} 주문이 대기 중입니다."

    fn = getattr(getattr(self, "upbit", None), "sell_best_order", None)
    if not callable(fn):
        # Fallback to market sell
        return _place_sell_order(self, ticker, qty, side=side, session_id=session_id, source=source, identifier=client_id)

    def _attempt_best_sell():
        return api_call_with_retry(
            self,
            fn,
            ticker,
            qty,
            identifier=client_id,
            time_in_force=time_in_force,
            operation_name=f"sell_best_order:{ticker}",
            rate_group="order",
            max_retries=1,
        )

    result = _create_order_confirm_first(self, _attempt_best_sell, client_id, operation_name=f"sell_best_order:{ticker}")
    if result and "uuid" in result:
        self.order_service.mark_pending(
            ticker,
            side,
            result["uuid"],
            session_id=session_id,
            source=source,
            identifier=client_id,
        )
        self._transition_pending(ticker, "wait", reason="best_sell_order_submitted", side="SELL")
        self._mark_reconciliation_dirty()
        return True, result, ""
    return False, result, "최유리 매도 주문 응답이 비정상입니다."


def _api_buy_market_order(self, ticker, krw_amount, identifier=None):
    if self._is_paper_mode():
        return None
    if not getattr(self, "upbit", None):
        return None
    fn = self.upbit.buy_market_order
    kwargs = {}
    if identifier and _fn_supports_kw(fn, "identifier"):
        kwargs["identifier"] = identifier

    def _attempt():
        return api_call_with_retry(
            self,
            fn,
            ticker,
            krw_amount,
            operation_name=f"buy_market_order:{ticker}",
            rate_group="order",
            max_retries=1,
            **kwargs,
        )

    return _create_order_confirm_first(self, _attempt, identifier, operation_name=f"buy_market_order:{ticker}")


def _api_sell_market_order(self, ticker, qty, identifier=None):
    if self._is_paper_mode():
        return None
    if not getattr(self, "upbit", None):
        return None
    fn = self.upbit.sell_market_order
    kwargs = {}
    if identifier and _fn_supports_kw(fn, "identifier"):
        kwargs["identifier"] = identifier

    def _attempt():
        return api_call_with_retry(
            self,
            fn,
            ticker,
            qty,
            operation_name=f"sell_market_order:{ticker}",
            rate_group="order",
            max_retries=1,
            **kwargs,
        )

    return _create_order_confirm_first(self, _attempt, identifier, operation_name=f"sell_market_order:{ticker}")
