from __future__ import annotations

import datetime
import json
import os
import time
from typing import Any

from upbit_autotrader.core.config import Config
from upbit_autotrader.services.rate_limit import RateLimitState
from upbit_autotrader.strategies.meta_signal import StrategyPerformanceTracker

try:
    from upbit_autotrader.notifications.notifiers import EventType
except ImportError:
    EventType = None


def _ensure_order_stability_state(self):
    if not hasattr(self, "_reserved_krw_by_ticker"):
        self._reserved_krw_by_ticker = {}
    if not hasattr(self, "_active_session_id"):
        self._active_session_id = 0
    if not hasattr(self, "_order_error_log_ts"):
        self._order_error_log_ts = {}
    if not hasattr(self, "_manual_review_queue"):
        self._manual_review_queue = {}
    if not hasattr(self, "_orphan_events"):
        self._orphan_events = []
    if not hasattr(self, "_ops_alert_last_ts"):
        self._ops_alert_last_ts = {}
    if not hasattr(self, "_api_last_call_ts"):
        self._api_last_call_ts = 0.0
    if not hasattr(self, "_api_last_call_ts_by_group"):
        self._api_last_call_ts_by_group = {}
    if not hasattr(self, "_balance_last_refresh_ts"):
        self._balance_last_refresh_ts = 0.0
    if not hasattr(self, "_rate_limit_state"):
        self._rate_limit_state = RateLimitState(
            min_interval_by_group=dict(getattr(Config, "API_MIN_INTERVAL_BY_GROUP_SEC", {}) or {})
        )
    if not hasattr(self, "_risk_snapshot_cache"):
        self._risk_snapshot_cache = {"ts": 0.0, "value": None}
    if not hasattr(self, "_last_price_update_ts"):
        self._last_price_update_ts = 0.0
    if not hasattr(self, "_price_feed_recovery_attempted"):
        self._price_feed_recovery_attempted = False
    if not hasattr(self, "_stale_sell_only_evaluated"):
        self._stale_sell_only_evaluated = False
    if not hasattr(self, "_twap_buy_plans"):
        self._twap_buy_plans = {}
    if not hasattr(self, "_twap_sell_plans"):
        self._twap_sell_plans = {}
    if not hasattr(self, "_reconciliation_dirty"):
        self._reconciliation_dirty = False
    if not hasattr(self, "_manual_review_row_keys"):
        self._manual_review_row_keys = []
    if not hasattr(self, "persist_reconciliation_state"):
        self.persist_reconciliation_state = bool(getattr(Config, "DEFAULT_PERSIST_RECONCILIATION_STATE", False))
    if not hasattr(self, "strategy_perf_tracker") or self.strategy_perf_tracker is None:
        self.strategy_perf_tracker = StrategyPerformanceTracker()
    ensure_market_regime = getattr(self, "_ensure_market_regime_state", None)
    if callable(ensure_market_regime):
        ensure_market_regime()


def _mark_reconciliation_dirty(self):
    _ensure_order_stability_state(self)
    self._reconciliation_dirty = True


def _safe_parse_iso_datetime(raw):
    try:
        return datetime.datetime.fromisoformat(str(raw or "").strip())
    except Exception:
        return None


def _emit_order_lifecycle_event(
    self,
    event_type,
    *,
    ticker="",
    uuid="",
    session_id=0,
    state_from="",
    state_to="",
    reason="",
    source="",
    metadata=None,
):
    logger = getattr(self, "logger", None)
    try:
        path = str(
            getattr(Config, "ORDER_LIFECYCLE_LOG_FILE", "logs/order_lifecycle.jsonl")
            or "logs/order_lifecycle.jsonl"
        )
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        try:
            max_bytes = int(getattr(Config, "ORDER_LIFECYCLE_MAX_BYTES", 10 * 1024 * 1024) or 0)
        except (TypeError, ValueError):
            max_bytes = 0
        if max_bytes > 0:
            try:
                if os.path.exists(path) and os.path.getsize(path) >= max_bytes:
                    rotated = f"{path}.1"
                    if os.path.exists(rotated):
                        os.remove(rotated)
                    os.replace(path, rotated)
            except Exception:
                pass
        payload = {
            "timestamp": datetime.datetime.now().isoformat(),
            "event_type": str(event_type or ""),
            "ticker": str(ticker or ""),
            "uuid": str(uuid or ""),
            "session_id": int(session_id or 0),
            "state_from": str(state_from or ""),
            "state_to": str(state_to or ""),
            "reason": str(reason or ""),
            "source": str(source or ""),
            "metadata": dict(metadata or {}),
        }
        with open(path, "a", encoding="utf-8") as fp:
            fp.write(json.dumps(payload, ensure_ascii=False))
            fp.write("\n")
    except Exception as exc:
        if logger is not None:
            logger.warning(f"order lifecycle 로그 저장 실패: {exc}")


def _sanitize_twap_buy_plans(plans):
    # ISSUE-007: reconciliation 저장용으로 TWAP 잔여 계획을 JSON-safe 형태로 정제한다.
    sanitized = {}
    for ticker, plan in dict(plans or {}).items():
        if not isinstance(plan, dict):
            continue
        try:
            slices = [float(v) for v in list(plan.get("slices", []) or []) if float(v) > 0]
        except (TypeError, ValueError):
            continue
        sanitized[str(ticker)] = {
            "slices": slices,
            "next_idx": max(0, int(plan.get("next_idx", 0) or 0)),
            "interval_sec": max(0, int(plan.get("interval_sec", 8) or 0)),
            "session_id": int(plan.get("session_id", 0) or 0),
            "curr_price": float(plan.get("curr_price", 0.0) or 0.0),
            "skipped_slices": max(0, int(plan.get("skipped_slices", 0) or 0)),
            "skipped_notional_krw": max(0.0, float(plan.get("skipped_notional_krw", 0.0) or 0.0)),
        }
    return sanitized


def _sanitize_twap_sell_plans(plans):
    # 매도 TWAP 잔여 계획을 reconciliation 저장용으로 JSON-safe 형태로 정제한다.
    sanitized = {}
    for ticker, plan in dict(plans or {}).items():
        if not isinstance(plan, dict):
            continue
        try:
            quantities = [float(v) for v in list(plan.get("quantities", []) or []) if float(v) > 0]
        except (TypeError, ValueError):
            continue
        sanitized[str(ticker)] = {
            "quantities": quantities,
            "next_idx": max(0, int(plan.get("next_idx", 0) or 0)),
            "interval_sec": max(0, int(plan.get("interval_sec", 8) or 0)),
            "session_id": int(plan.get("session_id", 0) or 0),
            "curr_price": float(plan.get("curr_price", 0.0) or 0.0),
            "skipped_slices": max(0, int(plan.get("skipped_slices", 0) or 0)),
            "skipped_notional_krw": max(0.0, float(plan.get("skipped_notional_krw", 0.0) or 0.0)),
        }
    return sanitized


def _build_reconciliation_state(self):
    _ensure_order_stability_state(self)
    pending = self.order_service.list_pending() if hasattr(self.order_service, "list_pending") else {}
    return {
        "pending_orders": pending,
        "manual_review_queue": dict(getattr(self, "_manual_review_queue", {}) or {}),
        "orphan_events": list(getattr(self, "_orphan_events", []) or []),
        "reserved_krw_by_ticker": dict(getattr(self, "_reserved_krw_by_ticker", {}) or {}),
        "twap_buy_plans": _sanitize_twap_buy_plans(getattr(self, "_twap_buy_plans", {}) or {}),
        "twap_sell_plans": _sanitize_twap_sell_plans(getattr(self, "_twap_sell_plans", {}) or {}),
        "active_session_id": int(getattr(self, "_active_session_id", 0) or 0),
    }


def _auto_recover_open_orders_enabled(self):
    # ISSUE-004: 시작 시 거래소 미체결 전수 재조회 여부. 위젯이 없으면 기본값(ON)을 쓴다.
    chk = getattr(self, "chk_auto_recover_open_orders", None)
    if chk is not None and hasattr(chk, "isChecked"):
        try:
            return bool(chk.isChecked())
        except Exception:
            pass
    return bool(getattr(Config, "DEFAULT_AUTO_RECOVER_OPEN_ORDERS", True))


def _persist_reconciliation_state(self, force=False):
    _ensure_order_stability_state(self)
    store = getattr(self, "reconciliation_store", None)
    if store is None or not hasattr(store, "save"):
        return False
    if not bool(getattr(self, "persist_reconciliation_state", False)):
        # ISSUE-003: OFF이어도 종료 시점(force)에는 전체 스냅샷을 남긴다.
        # 주기 저장(force=False)은 건너뛰어 OFF 의미를 유지하되, 종료 스냅샷에는
        # 수동검토큐·TWAP 계획까지 포함해 다음 시작 복원에서 살린다.
        if not force:
            return False
        state = _build_reconciliation_state(self)
        return bool(store.save(state))
    if not force and not bool(getattr(self, "_reconciliation_dirty", False)):
        return False
    state = _build_reconciliation_state(self)
    ok = bool(store.save(state))
    if ok:
        self._reconciliation_dirty = False
    return ok


def _load_reconciliation_state(self):
    _ensure_order_stability_state(self)
    store = getattr(self, "reconciliation_store", None)
    if not bool(getattr(self, "persist_reconciliation_state", False)):
        # ISSUE-003: 종료 스냅샷이 전체 상태이므로 OFF에서도 pending 외에
        # 수동검토큐·TWAP 계획·예약금을 함께 복원한다. 강제 종료로 날아간
        # 주문 맥락을 살리는 것이 OFF 취지(주기 저장 생략)보다 우선한다.
        if store is None or not hasattr(store, "load"):
            return
        try:
            payload = store.load() or {}
        except Exception:
            return
        try:
            pending_orders = dict(payload.get("pending_orders", {}) or {})
        except Exception:
            pending_orders = {}
        if pending_orders and hasattr(self, "order_service"):
            restore = getattr(self.order_service, "restore_pending_orders", None)
            if callable(restore):
                restore(pending_orders)
            else:
                self.order_service.pending_orders = dict(pending_orders)
            self.pending_orders = self.order_service.pending_orders
        self._manual_review_queue = dict(payload.get("manual_review_queue", {}) or {})
        restored_plans = _sanitize_twap_buy_plans(payload.get("twap_buy_plans", {}) or {})
        if restored_plans and hasattr(self, "log"):
            try:
                self.log(f"TWAP 잔여 계획 {len(restored_plans)}건을 복원했습니다.")
            except Exception:
                pass
        self._twap_buy_plans = restored_plans
        self._twap_sell_plans = _sanitize_twap_sell_plans(payload.get("twap_sell_plans", {}) or {})
        self._orphan_events = list(payload.get("orphan_events", []) or [])
        try:
            self._reserved_krw_by_ticker = {
                str(k): float(v or 0.0)
                for k, v in dict(payload.get("reserved_krw_by_ticker", {}) or {}).items()
            }
        except Exception:
            pass
        self._reconciliation_dirty = False
        if hasattr(self, "refresh_manual_review_table"):
            try:
                self.refresh_manual_review_table()
            except Exception:
                pass
        return
    if store is None or not hasattr(store, "load"):
        return
    if store is None or not hasattr(store, "load"):
        return
    payload = store.load() or {}
    pending_orders = payload.get("pending_orders", {})
    if hasattr(self, "order_service") and isinstance(pending_orders, dict):
        restore = getattr(self.order_service, "restore_pending_orders", None)
        if callable(restore):
            restore(pending_orders)
        else:
            self.order_service.pending_orders = dict(pending_orders)
        self.pending_orders = self.order_service.pending_orders
    self._manual_review_queue = dict(payload.get("manual_review_queue", {}) or {})
    restored_plans = _sanitize_twap_buy_plans(payload.get("twap_buy_plans", {}) or {})
    if restored_plans and hasattr(self, "log"):
        try:
            self.log(f"TWAP 잔여 계획 {len(restored_plans)}건을 복원했습니다.")
        except Exception:
            pass
    self._twap_buy_plans = restored_plans
    self._twap_sell_plans = _sanitize_twap_sell_plans(payload.get("twap_sell_plans", {}) or {})
    self._orphan_events = list(payload.get("orphan_events", []) or [])
    self._reserved_krw_by_ticker = {
        str(k): float(v or 0.0)
        for k, v in dict(payload.get("reserved_krw_by_ticker", {}) or {}).items()
    }
    self._active_session_id = int(payload.get("active_session_id", getattr(self, "_active_session_id", 0)) or 0)
    self._reconciliation_dirty = False
    if hasattr(self, "refresh_manual_review_table"):
        self.refresh_manual_review_table()


def _persist_strategy_performance(self):
    tracker = getattr(self, "strategy_perf_tracker", None)
    if tracker is None or not hasattr(tracker, "save"):
        return False
    return bool(tracker.save(getattr(Config, "STRATEGY_PERF_FILE", "strategy_performance.json")))


def _transition_pending(self, ticker, next_state, reason="", metadata=None, side=None):
    if not hasattr(self, "order_service") or not hasattr(self.order_service, "transition_pending"):
        return False
    getter: Any = getattr(self.order_service, "get_pending", None)
    pending_before: Any = getter(ticker, side=side) if callable(getter) else None
    if pending_before is None and side is not None and callable(getter):
        try:
            pending_before = getter(ticker)
        except TypeError:
            pending_before = None
    state_from = str((pending_before or {}).get("lifecycle_state", ""))
    transitioned = bool(
        self.order_service.transition_pending(
            ticker=ticker,
            next_state=next_state,
            reason=reason,
            metadata=metadata or {},
            side=side,
        )
    )
    if transitioned:
        pending_after = self.order_service.get_pending(ticker) if hasattr(self.order_service, "get_pending") else None
        _mark_reconciliation_dirty(self)
        _emit_order_lifecycle_event(
            self,
            "pending_transition",
            ticker=ticker,
            uuid=(pending_after or pending_before or {}).get("uuid", ""),
            session_id=(pending_after or pending_before or {}).get("session_id", 0),
            state_from=state_from,
            state_to=str(next_state or ""),
            reason=reason,
            source=(pending_after or pending_before or {}).get("source", ""),
            metadata=metadata or {},
        )
    return transitioned


def _register_manual_review(self, ticker, uuid, reason, order=None, extra=None):
    _ensure_order_stability_state(self)
    if not self._manual_review_on_timeout():
        return
    pending: Any = None
    if hasattr(self, "order_service"):
        find_by_uuid = getattr(self.order_service, "get_pending_by_uuid", None)
        if callable(find_by_uuid) and uuid:
            try:
                found_pair: Any = find_by_uuid(uuid)
                _found_ticker, pending = found_pair
            except Exception:
                pending = None
        if pending is None:
            try:
                pending = self.order_service.get_pending(ticker)
            except TypeError:
                pending = None
    if pending and hasattr(self.order_service, "update_pending"):
        self.order_service.update_pending(ticker, needs_manual_review=True)
    _transition_pending(self, ticker, "manual_review", reason=reason, metadata={"uuid": uuid})
    payload = {
        "ticker": ticker,
        "uuid": str(uuid or ""),
        "reason": reason,
        "queued_at": datetime.datetime.now().isoformat(),
        "pending": dict(pending or {}),
        "order": dict(order or {}),
        "extra": dict(extra or {}),
    }
    key = str(uuid or f"{ticker}:{payload['queued_at']}")
    self._manual_review_queue[key] = payload
    _mark_reconciliation_dirty(self)
    _emit_order_lifecycle_event(
        self,
        "manual_review_registered",
        ticker=ticker,
        uuid=uuid,
        session_id=(pending or {}).get("session_id", 0),
        state_from=str((pending or {}).get("lifecycle_state", "")),
        state_to="manual_review",
        reason=reason,
        source=(pending or {}).get("source", ""),
        metadata={"queue_key": key, "extra": dict(extra or {})},
    )
    _ops_alert(
        self,
        level="warning",
        message=f"[{ticker}] 수동검토 큐 적재: {reason}",
        key=f"manual_review:{ticker}:{key}",
        cooldown=30,
    )
    if hasattr(self, "refresh_manual_review_table"):
        self.refresh_manual_review_table()


def _register_orphan_event(self, ticker, uuid, side, state, session_id, source):
    _ensure_order_stability_state(self)
    event = {
        "timestamp": datetime.datetime.now().isoformat(),
        "ticker": ticker,
        "uuid": str(uuid or ""),
        "side": str(side or ""),
        "state": str(state or ""),
        "session_id": int(session_id or 0),
        "active_session_id": int(getattr(self, "_active_session_id", 0) or 0),
        "source": str(source or ""),
    }
    self._orphan_events.append(event)
    if len(self._orphan_events) > 500:
        self._orphan_events = self._orphan_events[-500:]
    _mark_reconciliation_dirty(self)
    _emit_order_lifecycle_event(
        self,
        "orphan_registered",
        ticker=ticker,
        uuid=uuid,
        session_id=session_id,
        state_from="",
        state_to=str(state or ""),
        reason="session_mismatch_orphan",
        source=source,
        metadata={"active_session_id": int(getattr(self, "_active_session_id", 0) or 0), "side": str(side or "")},
    )
    _ops_alert(
        self,
        level="warning",
        message=f"[{ticker}] 세션 불일치 orphan 이벤트 감지 ({state})",
        key=f"orphan:{event['uuid']}:{event['active_session_id']}",
        cooldown=20,
    )


def _handle_session_mismatch_terminal(self, ticker, uuid, side, state, session_id, source):
    _register_orphan_event(self, ticker, uuid, side, state, session_id, source)
    if str(state or "").lower() in ("done", "cancel"):
        if hasattr(self.order_service, "clear_pending_if_uuid"):
            self.order_service.clear_pending_if_uuid(ticker, uuid)
        else:
            self.order_service.clear_pending(ticker)
        if str(side or "").upper() == "BUY":
            self._release_reserved_krw(ticker)
        self._sync_account_holdings_to_universe(account_holdings=None, include_external=True)


def _ops_alert(self, level, message, key, cooldown: float | int = 10):
    _ensure_order_stability_state(self)
    now_ts = time.time()
    cache_key = str(key or message)
    last_ts = float(self._ops_alert_last_ts.get(cache_key, 0.0) or 0.0)
    if cooldown and (now_ts - last_ts) < float(cooldown):
        return
    self._ops_alert_last_ts[cache_key] = now_ts
    if hasattr(self, "log"):
        self.log(message)
    logger = getattr(self, "logger", None)
    if logger is not None:
        level_name = str(level or "info").lower()
        if level_name == "error":
            logger.error(message)
        elif level_name == "warning":
            logger.warning(message)
        else:
            logger.info(message)
    if hasattr(self, "send_notification"):
        try:
            self.send_notification("Upbit Pro Trader", message)
        except Exception:
            pass
    manager = getattr(self, "notification_manager", None)
    if manager is not None and EventType is not None and hasattr(manager, "notify"):
        try:
            level_name = str(level or "info").lower()
            event_type = EventType.INFO
            if level_name == "warning":
                event_type = EventType.WARNING
            elif level_name == "error":
                event_type = EventType.ERROR
            manager.notify(event_type, message)
        except Exception:
            pass


def _recover_exchange_open_orders(self):
    """
    Check for live exchange open orders via GET /v1/orders/open on startup / reconcile
    and register unknown ones to manual review / pending state.
    """
    _ensure_order_stability_state(self)
    if self._is_paper_mode():
        return 0
    if not getattr(self, "is_connected", False) or not getattr(self, "upbit", None):
        return 0

    open_getter = getattr(self, "_api_get_open_orders", None)
    if not callable(open_getter):
        return 0

    recovered_count = 0
    try:
        raw_open = open_getter()
        open_orders = list(raw_open) if isinstance(raw_open, (list, tuple)) else []
        for order in open_orders:
            if not isinstance(order, dict):
                continue
            uuid_val = str(order.get("uuid") or "").strip()
            market = str(order.get("market") or "").strip()
            if not uuid_val or not market:
                continue

            # If order is already tracked in pending_orders, skip (uuid-first
            # so a SELL slot never hides a tracked BUY uuid and vice versa)
            if hasattr(self, "order_service"):
                find_by_uuid = getattr(self.order_service, "get_pending_by_uuid", None)
                if callable(find_by_uuid):
                    found_pair: Any = find_by_uuid(uuid_val)
                    tracked_ticker, _tracked = found_pair
                    if tracked_ticker:
                        continue
                elif self.order_service.has_pending(market):
                    pending = self.order_service.get_pending(market)
                    if str((pending or {}).get("uuid")) == uuid_val:
                        continue

            # Unrecognized open order on exchange
            recovered_count += 1
            reason = f"거래소 미체결 주문 감지 (state={order.get('state')})"
            _register_manual_review(self, market, uuid_val, reason, order=order, extra={"auto_recovered": True})
            if hasattr(self, "log"):
                self.log(f"⚠️ [{market}] 거래소 미체결 주문 자동 감지 및 수동검토 등록 ({uuid_val[:8]}...)")
    except Exception as e:
        if hasattr(self, "logger"):
            self.logger.warning(f"거래소 미체결 주문 복구 확인 실패: {e}")

    return recovered_count


def _next_trading_session(self):
    _ensure_order_stability_state(self)
    self._active_session_id += 1
    _mark_reconciliation_dirty(self)
    return self._active_session_id
