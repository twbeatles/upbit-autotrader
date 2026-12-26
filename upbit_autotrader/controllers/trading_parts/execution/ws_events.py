from __future__ import annotations

from typing import Any

try:
    from upbit_autotrader.notifications.notifiers import EventType
except ImportError:
    EventType = None



def _handle_ws_order_event(self, data: dict):
    """Handle real-time private myOrder WebSocket events."""
    if not isinstance(data, dict):
        return
    market = str(data.get("code") or data.get("market") or "").strip()
    uuid_val = str(data.get("uuid") or "").strip()
    state = str(data.get("state") or "").strip().lower()
    if not market or not uuid_val:
        return

    if not hasattr(self, "order_service"):
        return
    pending: Any = None
    find_by_uuid = getattr(self.order_service, "get_pending_by_uuid", None)
    if callable(find_by_uuid):
        try:
            found_pair: Any = find_by_uuid(uuid_val)
            _tracked_ticker, pending = found_pair
        except Exception:
            pending = None
    if pending is None and self.order_service.has_pending(market):
        candidate = self.order_service.get_pending(market)
        if str((candidate or {}).get("uuid")) == uuid_val:
            pending = candidate
    if pending and str(pending.get("uuid")) == uuid_val:
        side = pending.get("side_group") or pending.get("side")
        if state in ("trade", "done"):
            self._transition_pending(market, "done" if state == "done" else "wait", reason=f"ws_myorder_{state}", side=side)
            self._mark_reconciliation_dirty()
        elif state in ("cancel", "cancelled"):
            self._transition_pending(market, "cancel", reason="ws_myorder_cancel", side=side)
            self._mark_reconciliation_dirty()
        elif state == "prevented":
            # SMP 자전거래 방지 부분 차감: 주문은 유지되므로 REST 재조회를 앞당긴다.
            self._mark_reconciliation_dirty()
