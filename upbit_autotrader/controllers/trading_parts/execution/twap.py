from __future__ import annotations

from PySide6.QtCore import QTimer

from upbit_autotrader.core.config import Config

from .validation import (
    _market_regime_fields_dict,
    _validate_live_order_request,
)

try:
    from upbit_autotrader.notifications.notifiers import EventType
except ImportError:
    EventType = None



def _start_twap_buy(self, ticker, curr_price, slices, session_id):
    self._ensure_order_stability_state()
    if not slices:
        return False
    self._twap_buy_plans[ticker] = {
        "slices": [float(v) for v in slices if float(v) > 0],
        "next_idx": 0,
        "interval_sec": int(self._get_spin_value("spin_twap_interval_sec", getattr(Config, "DEFAULT_TWAP_INTERVAL_SEC", 8))),
        "session_id": int(session_id or 0),
        "curr_price": float(curr_price or 0.0),
        # ISSUE-007: 5000원 미만으로 버려진 조각 집계 (reconciliation 영속화 대상).
        "skipped_slices": 0,
        "skipped_notional_krw": 0.0,
    }
    self._mark_reconciliation_dirty()
    return _run_next_twap_buy_slice(self, ticker)


def _run_next_twap_buy_slice(self, ticker):
    self._ensure_order_stability_state()
    plan = dict(getattr(self, "_twap_buy_plans", {}).get(ticker, {}) or {})
    if not plan:
        return False
    if self.order_service.has_pending(ticker, side="BUY"):
        return False

    slices = list(plan.get("slices", []) or [])
    idx = int(plan.get("next_idx", 0) or 0)
    if idx >= len(slices):
        self._twap_buy_plans.pop(ticker, None)
        return False

    amount = float(slices[idx] or 0.0)
    if amount < 5000.0:
        # ISSUE-007: 버려진 조각을 집계하고 다음 슬라이스로 넘어간다.
        plan["skipped_slices"] = int(plan.get("skipped_slices", 0) or 0) + 1
        plan["skipped_notional_krw"] = float(plan.get("skipped_notional_krw", 0.0) or 0.0) + amount
        plan["next_idx"] = idx + 1
        self._twap_buy_plans[ticker] = plan
        self._mark_reconciliation_dirty()
        self.log(
            f"[{ticker}] TWAP 조각 스킵 (5000원 미만 {amount:,.0f}원, "
            f"누적 {plan['skipped_slices']}건)"
        )
        return _run_next_twap_buy_slice(self, ticker)

    # ISSUE-007: 슬라이스 사이에 마켓 상태가 바뀌었을 수 있어 시작 시 1회가 아니라
    # 슬라이스마다 chance 검증을 다시 돈다.
    can_slice, slice_err, _slice_chance = _validate_live_order_request(
        self, ticker, "BUY", notional_krw=amount
    )
    if not can_slice:
        self.log(f"[ERROR] [{ticker}] TWAP 슬라이스 검증 실패로 중단: {slice_err}")
        self._twap_buy_plans.pop(ticker, None)
        self._mark_reconciliation_dirty()
        return False

    session_id = int(plan.get("session_id", 0) or 0)
    if not self._reserve_krw_for_buy(ticker, amount, session_id=session_id):
        self.log(f"[{ticker}] TWAP 가용 잔고 부족으로 중단")
        self._twap_buy_plans.pop(ticker, None)
        self._mark_reconciliation_dirty()
        return False

    ok, result, err_msg = self._place_buy_order(
        ticker,
        amount,
        session_id=session_id,
        source=f"twap_buy_{idx + 1}/{len(slices)}",
    )
    if not ok or not result or "uuid" not in result:
        self._release_reserved_krw(ticker)
        self.log(f"[ERROR] [{ticker}] TWAP 매수 주문 실패: {err_msg}")
        self._twap_buy_plans.pop(ticker, None)
        self._mark_reconciliation_dirty()
        return False

    info = self.universe.get(ticker)
    if hasattr(self.order_service, "update_pending"):
        market_regime_fields = _market_regime_fields_dict(self._resolve_market_regime_fields(info=info))
        self.order_service.update_pending(
            ticker,
            side="BUY",
            execution_mode="twap_market",
            twap_slice_index=int(idx + 1),
            twap_slice_count=int(len(slices)),
            twap_skipped_slices=int(plan.get("skipped_slices", 0) or 0),
            twap_skipped_notional_krw=float(plan.get("skipped_notional_krw", 0.0) or 0.0),
            expected_slippage_bps=float((info or {}).get("last_expected_slippage_bps", 0.0) or 0.0),
            strategy_score=float((info or {}).get("last_strategy_score", 0.0) or 0.0),
            meta_score=float((info or {}).get("last_meta_score", 0.0) or 0.0),
            risk_state=str((info or {}).get("last_risk_state", "normal") or "normal"),
            **market_regime_fields,
        )
    self._mark_reconciliation_dirty()

    if info:
        info["state"] = "주문중"
        self.set_table_item(info["row"], 4, "주문중", "#ffc107")

    plan["next_idx"] = idx + 1
    self._twap_buy_plans[ticker] = plan
    self.log(f"📤 [{ticker}] TWAP 매수 {idx + 1}/{len(slices)}: {amount:,.0f}원")
    QTimer.singleShot(2000, lambda t=ticker, u=result["uuid"], s=session_id: self.check_buy_execution(t, u, retry_count=0, session_id=s))
    return True


def _schedule_next_twap_buy_slice(self, ticker):
    self._ensure_order_stability_state()
    plan = self._twap_buy_plans.get(ticker)
    if not plan:
        return
    if self.order_service.has_pending(ticker, side="BUY"):
        return
    idx = int(plan.get("next_idx", 0) or 0)
    total = len(plan.get("slices", []) or [])
    if idx >= total:
        self._twap_buy_plans.pop(ticker, None)
        self.log(f"✅ [{ticker}] TWAP 매수 시퀀스 완료")
        return
    delay_ms = int(max(0, int(plan.get("interval_sec", 8) or 8)) * 1000)
    QTimer.singleShot(delay_ms, lambda t=ticker: _run_next_twap_buy_slice(self, t))


def _split_sell_quantities(qty_total, slices, ref_price):
    """매도 TWAP 수량 분할. slice 금액 비중에 비례해 나누고 마지막 조각이 나머지를 받는다."""
    amounts = [float(v or 0.0) for v in (slices or [])]
    amounts = [v for v in amounts if v > 0]
    total_qty = float(qty_total or 0.0)
    if not amounts or total_qty <= 0:
        return []
    if ref_price <= 0 or sum(amounts) <= 0:
        per = total_qty / len(amounts)
        return [per] * len(amounts)
    quantities = []
    acc = 0.0
    total_notional = sum(amounts)
    for i, amt in enumerate(amounts):
        if i == len(amounts) - 1:
            quantities.append(max(0.0, total_qty - acc))
        else:
            q = total_qty * amt / total_notional
            quantities.append(max(0.0, q))
            acc += max(0.0, q)
    return [q for q in quantities if q > 0]


def _start_twap_sell(self, ticker, curr_price, qty_total, slices, session_id):
    self._ensure_order_stability_state()
    if not slices:
        return False
    quantities = _split_sell_quantities(qty_total, slices, float(curr_price or 0.0))
    if not quantities:
        return False
    self._twap_sell_plans[ticker] = {
        "quantities": [float(v) for v in quantities if float(v) > 0],
        "next_idx": 0,
        "interval_sec": int(self._get_spin_value("spin_twap_interval_sec", getattr(Config, "DEFAULT_TWAP_INTERVAL_SEC", 8))),
        "session_id": int(session_id or 0),
        "curr_price": float(curr_price or 0.0),
        "skipped_slices": 0,
        "skipped_notional_krw": 0.0,
    }
    self._mark_reconciliation_dirty()
    return _run_next_twap_sell_slice(self, ticker)


def _run_next_twap_sell_slice(self, ticker):
    self._ensure_order_stability_state()
    plan = dict(getattr(self, "_twap_sell_plans", {}).get(ticker, {}) or {})
    if not plan:
        return False
    if self.order_service.has_pending(ticker, side="SELL"):
        return False

    info = self.universe.get(ticker) if hasattr(self, "universe") else None
    remaining_qty = float((info or {}).get("qty", 0.0) or 0.0)
    if remaining_qty <= 0:
        self._twap_sell_plans.pop(ticker, None)
        self._mark_reconciliation_dirty()
        self.log(f"[{ticker}] TWAP 매도 잔여 수량이 없어 시퀀스를 종료합니다.")
        return False

    quantities = list(plan.get("quantities", []) or [])
    idx = int(plan.get("next_idx", 0) or 0)
    if idx >= len(quantities):
        self._twap_sell_plans.pop(ticker, None)
        return False

    ref_price = float((info or {}).get("current", 0.0) or plan.get("curr_price", 0.0) or 0.0)
    qty = min(float(quantities[idx] or 0.0), remaining_qty)
    if ref_price > 0 and qty * ref_price < 5000.0:
        # 매수 조각과 동일하게 5000원 미만 조각은 집계하고 다음으로 넘어간다.
        plan["skipped_slices"] = int(plan.get("skipped_slices", 0) or 0) + 1
        plan["skipped_notional_krw"] = float(plan.get("skipped_notional_krw", 0.0) or 0.0) + qty * ref_price
        plan["next_idx"] = idx + 1
        self._twap_sell_plans[ticker] = plan
        self._mark_reconciliation_dirty()
        self.log(
            f"[{ticker}] TWAP 매도 조각 스킵 (5000원 미만 {qty * ref_price:,.0f}원, "
            f"누적 {plan['skipped_slices']}건)"
        )
        return _run_next_twap_sell_slice(self, ticker)

    # 슬라이스마다 chance 검증을 다시 돈다(시작 시 1회가 아니라 매 조각 검증).
    can_slice, slice_err, _slice_chance = _validate_live_order_request(
        self, ticker, "SELL", qty=qty, ref_price=max(ref_price, float((info or {}).get("buy_price", 0.0) or 0.0))
    )
    if not can_slice:
        self.log(f"[ERROR] [{ticker}] TWAP 매도 슬라이스 검증 실패로 중단: {slice_err}")
        self._twap_sell_plans.pop(ticker, None)
        self._mark_reconciliation_dirty()
        return False

    import uuid as _uuid

    from upbit_autotrader.controllers.trading_parts.order_api.placement import (
        _fn_supports_kw,
        _recover_uncertain_order,
    )

    session_id = int(plan.get("session_id", 0) or 0)
    slice_client_id = f"tsell-{_uuid.uuid4().hex[:16]}"
    slice_kwargs = {
        "side": "SELL",
        "session_id": session_id,
        "source": f"twap_sell_{idx + 1}/{len(quantities)}",
    }
    if _fn_supports_kw(self._place_sell_order, "identifier"):
        slice_kwargs["identifier"] = slice_client_id
    try:
        ok, result, err_msg = self._place_sell_order(ticker, qty, **slice_kwargs)
    except Exception as e:
        recovered = _recover_uncertain_order(
            self,
            ticker,
            side="SELL",
            identifier=slice_client_id,
            session_id=session_id,
            source=f"twap_sell_{idx + 1}/{len(quantities)}",
            reason=f"twap_sell_exception:{e}",
        )
        if recovered:
            plan["next_idx"] = idx + 1
            self._twap_sell_plans[ticker] = plan
            self._mark_reconciliation_dirty()
            recovered_pending = self.order_service.get_pending(ticker, side="SELL") or {}
            recovered_uuid = str(recovered_pending.get("uuid", "") or "")
            QTimer.singleShot(2000, lambda t=ticker, u=recovered_uuid, s=session_id: self.check_sell_execution(t, u, "TWAP 매도", retry_count=0, session_id=s))
            return True
        self.log(f"[ERROR] [{ticker}] TWAP 매도 주문 실패: {e}")
        self._twap_sell_plans.pop(ticker, None)
        self._mark_reconciliation_dirty()
        return False
    if not ok or not result or "uuid" not in result:
        self.log(f"[ERROR] [{ticker}] TWAP 매도 주문 실패: {err_msg}")
        self._twap_sell_plans.pop(ticker, None)
        self._mark_reconciliation_dirty()
        return False

    if hasattr(self.order_service, "update_pending"):
        market_regime_fields = _market_regime_fields_dict(self._resolve_market_regime_fields(info=info))
        self.order_service.update_pending(
            ticker,
            side="SELL",
            requested_qty=float(qty or 0.0),
            sell_reason="TWAP 분할매도",
            context_label="TWAP 매도",
            execution_mode="twap_market",
            twap_slice_index=int(idx + 1),
            twap_slice_count=int(len(quantities)),
            twap_skipped_slices=int(plan.get("skipped_slices", 0) or 0),
            twap_skipped_notional_krw=float(plan.get("skipped_notional_krw", 0.0) or 0.0),
            expected_slippage_bps=float((info or {}).get("last_expected_slippage_bps", 0.0) or 0.0),
            strategy_score=float((info or {}).get("last_strategy_score", 0.0) or 0.0),
            meta_score=float((info or {}).get("last_meta_score", 0.0) or 0.0),
            risk_state=str((info or {}).get("last_risk_state", "normal") or "normal"),
            **market_regime_fields,
        )
    self._mark_reconciliation_dirty()

    if info:
        info["state"] = "매도주문중"
        self.set_table_item(info["row"], 4, "매도주문중", "#ffc107")

    plan["next_idx"] = idx + 1
    self._twap_sell_plans[ticker] = plan
    self.log(f"📤 [{ticker}] TWAP 매도 {idx + 1}/{len(quantities)}: {qty:.8f}")
    QTimer.singleShot(2000, lambda t=ticker, u=result["uuid"], s=session_id: self.check_sell_execution(t, u, "TWAP 매도", retry_count=0, session_id=s))
    return True


def _schedule_next_twap_sell_slice(self, ticker):
    self._ensure_order_stability_state()
    plans = getattr(self, "_twap_sell_plans", None)
    if not isinstance(plans, dict):
        return
    plan = plans.get(ticker)
    if not plan:
        return
    if self.order_service.has_pending(ticker, side="SELL"):
        return
    idx = int(plan.get("next_idx", 0) or 0)
    total = len(plan.get("quantities", []) or [])
    if idx >= total:
        plans.pop(ticker, None)
        self.log(f"✅ [{ticker}] TWAP 매도 시퀀스 완료")
        return
    delay_ms = int(max(0, int(plan.get("interval_sec", 8) or 8)) * 1000)
    QTimer.singleShot(delay_ms, lambda t=ticker: _run_next_twap_sell_slice(self, t))
