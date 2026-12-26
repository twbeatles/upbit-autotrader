from __future__ import annotations

from typing import Any, cast

from upbit_autotrader.ui.components.infobar import (
    notify_or_fallback as _notify_or_fallback,
)
from upbit_autotrader.ui.theme import semantic_color

# Runtime bindings injected by trading_controller facade
Config = cast(Any, None)
QColor = cast(Any, None)
QMessageBox = cast(Any, None)
QTableWidgetItem = cast(Any, None)
datetime = cast(Any, None)


def bind_runtime(**kwargs):
    globals().update(kwargs)



def _manual_review_age_text(self, age_sec):
    age_sec = max(0, int(age_sec or 0))
    if age_sec < 60:
        return f"{age_sec}s"
    if age_sec < 3600:
        return f"{age_sec // 60}m {age_sec % 60}s"
    hours = age_sec // 3600
    mins = (age_sec % 3600) // 60
    return f"{hours}h {mins}m"


def _side_aware_pending(self, ticker, payload):
    """payload 속 side로 슬롯을 먼저 찾고, 없으면 uuid/ticker 순으로 찾는다."""
    payload_pending = dict((payload or {}).get("pending", {}) or {})
    side = payload_pending.get("side_group") or payload_pending.get("side")
    uuid = str((payload or {}).get("uuid", "") or payload_pending.get("uuid", "") or "")
    if not hasattr(self, "order_service"):
        return None
    if side:
        try:
            found = self.order_service.get_pending(ticker, side=side)
        except TypeError:
            found = None
        if found is not None:
            return found
    find_by_uuid = getattr(self.order_service, "get_pending_by_uuid", None)
    if callable(find_by_uuid) and uuid:
        try:
            found_pair: Any = find_by_uuid(uuid)
            _found_ticker, found = found_pair
        except Exception:
            found = None
        if found is not None:
            return found
    try:
        return self.order_service.get_pending(ticker)
    except TypeError:
        return None


def _manual_review_pending_state(self, payload):
    pending = dict((payload or {}).get("pending", {}) or {})
    ticker = str((payload or {}).get("ticker", "") or "")
    live_pending = _side_aware_pending(self, ticker, payload)
    base = live_pending if isinstance(live_pending, dict) else pending
    state = str(base.get("lifecycle_state", "") or "").strip()
    if state:
        return state
    if live_pending is None:
        return "reconciled_or_cleared"
    return "submitted"


def _selected_manual_review_key(self):
    table = getattr(self, "manual_review_table", None)
    if table is None:
        return None
    row = int(table.currentRow())
    if row < 0:
        return None
    keys = list(getattr(self, "_manual_review_row_keys", []) or [])
    if row >= len(keys):
        return None
    return str(keys[row] or "")


def refresh_manual_review_table(self):
    table = getattr(self, "manual_review_table", None)
    if table is None:
        return
    self._ensure_order_stability_state()
    queue_rows = dict(getattr(self, "_manual_review_queue", {}) or {})
    age_alert_sec = int(getattr(Config, "DEFAULT_MANUAL_REVIEW_AGE_ALERT_SEC", 600))
    now = datetime.datetime.now()

    rows = []
    for key, payload in queue_rows.items():
        if not isinstance(payload, dict):
            continue
        queued_at = self._safe_parse_iso_datetime(payload.get("queued_at"))
        age_sec = int((now - queued_at).total_seconds()) if isinstance(queued_at, datetime.datetime) else 0
        rows.append((str(key), payload, queued_at, age_sec))
    rows.sort(key=lambda item: item[2] or datetime.datetime.min, reverse=True)

    table.setRowCount(0)
    self._manual_review_row_keys = []
    overdue_count = 0
    for key, payload, queued_at, age_sec in rows:
        row = table.rowCount()
        table.insertRow(row)
        self._manual_review_row_keys.append(key)

        ticker = str(payload.get("ticker", "") or "")
        uuid = str(payload.get("uuid", "") or "")
        reason = str(payload.get("reason", "") or "")
        pending_state = self._manual_review_pending_state(payload)
        queued_at_text = queued_at.strftime("%Y-%m-%d %H:%M:%S") if queued_at else "-"
        age_text = self._manual_review_age_text(age_sec)

        table.setItem(row, 0, QTableWidgetItem(queued_at_text))
        table.setItem(row, 1, QTableWidgetItem(age_text))
        table.setItem(row, 2, QTableWidgetItem(ticker))
        table.setItem(row, 3, QTableWidgetItem(uuid))
        table.setItem(row, 4, QTableWidgetItem(reason))
        table.setItem(row, 5, QTableWidgetItem(pending_state))

        if age_sec >= age_alert_sec:
            overdue_count += 1
            for col in range(0, 6):
                item = table.item(row, col)
                if item is not None:
                    item.setBackground(semantic_color("highlight"))
            self._ops_alert(
                level="warning",
                message=f"[{ticker or uuid}] 수동검토 큐 에이징 경고 ({age_text})",
                key=f"manual_review_aging:{key}",
                cooldown=60,
            )

    label = getattr(self, "lbl_manual_review_count", None)
    if label is not None:
        if overdue_count > 0:
            label.setText(f"수동검토 큐 {len(rows)}건 (지연 {overdue_count}건)")
        else:
            label.setText(f"수동검토 큐 {len(rows)}건")


def requery_selected_manual_review(self):
    key = self._selected_manual_review_key()
    if not key:
        _notify_or_fallback(self, "warning", "알림", "재조회할 수동검토 항목을 선택해주세요.", fallback=lambda: QMessageBox.information(self, "알림", "재조회할 수동검토 항목을 선택해주세요."))
        return
    payload = dict(getattr(self, "_manual_review_queue", {}).get(key, {}) or {})
    if not payload:
        self.log(f"[WARN] 선택한 수동검토 항목을 찾을 수 없습니다: {key}")
        return

    ticker = str(payload.get("ticker", "") or "")
    uuid = str(payload.get("uuid", "") or "")
    pending = _side_aware_pending(self, ticker, payload)
    if pending is not None:
        ticker = str(pending.get("ticker") or ticker)

    order = self._safe_get_order(uuid) if hasattr(self, "_safe_get_order") else None
    state = str((order or {}).get("state", "")).lower()
    payload["last_requery_at"] = datetime.datetime.now().isoformat()
    payload["last_known_state"] = state or "unknown"
    self._manual_review_queue[key] = payload
    self._mark_reconciliation_dirty()

    if state in ("done", "cancel") and pending:
        self._transition_pending(
            ticker,
            state,
            reason="manual_review_requery_terminal",
            metadata={"uuid": uuid, "queue_key": key},
        )
        self._reconcile_terminal_pending(ticker, pending)
        self.log(f"🔁 [{ticker}] 수동검토 재조회 terminal 감지: {state}")
    else:
        self.log(f"🔁 [{ticker}] 수동검토 재조회 결과: {state or 'unknown'}")

    self._emit_order_lifecycle_event(
        "manual_review_requery",
        ticker=ticker,
        uuid=uuid,
        session_id=int((pending or payload.get("pending", {})).get("session_id", 0) or 0),
        state_from=str((pending or payload.get("pending", {})).get("lifecycle_state", "manual_review")),
        state_to=state or "",
        reason="manual_review_requery",
        source=str((pending or payload.get("pending", {})).get("source", "")),
        metadata={"queue_key": key},
    )
    self.refresh_manual_review_table()


def _resolve_manual_review_payload(self, key):
    """큐 항목을 꺼내 (ticker, uuid, pending)을 돌려준다. 없으면 None."""
    payload = dict(getattr(self, "_manual_review_queue", {}).get(key, {}) or {})
    if not payload:
        self.log(f"[WARN] 선택한 수동검토 항목을 찾을 수 없습니다: {key}")
        return None
    ticker = str(payload.get("ticker", "") or "")
    uuid = str(payload.get("uuid", "") or "")
    pending = _side_aware_pending(self, ticker, payload)
    if pending is not None:
        ticker = str(pending.get("ticker") or ticker)
    return payload, ticker, uuid, pending


def _pop_manual_review_entry(self, key):
    queue = getattr(self, "_manual_review_queue", None)
    if isinstance(queue, dict):
        queue.pop(key, None)
    if hasattr(self, "_mark_reconciliation_dirty"):
        self._mark_reconciliation_dirty()


def resolve_selected_manual_review(self):
    """해제 = 재조회 후 분기(ISSUE-003).

    terminal(done/cancel)이면 reconcile로 이어 pending을 정리하고,
    미확인(wait/unknown)이면 pending을 유지한 채 큐에서만 뺀다.
    """
    key = self._selected_manual_review_key()
    if not key:
        _notify_or_fallback(self, "warning", "알림", "해제할 수동검토 항목을 선택해주세요.", fallback=lambda: QMessageBox.information(self, "알림", "해제할 수동검토 항목을 선택해주세요."))
        return
    resolved = _resolve_manual_review_payload(self, key)
    if resolved is None:
        return
    payload, ticker, uuid, pending = resolved
    pending_side = None
    if isinstance(pending, dict):
        pending_side = pending.get("side_group") or pending.get("side")

    order = None
    safe_get = getattr(self, "_safe_get_order", None)
    if callable(safe_get) and uuid:
        try:
            order = safe_get(uuid)
        except Exception:
            order = None
    state = str((order or {}).get("state", "")).lower() if isinstance(order, dict) else ""
    queued_pending = dict(payload.get("pending", {}) or {})

    _pop_manual_review_entry(self, key)
    if state in ("done", "cancel") and pending is not None:
        transition = getattr(self, "_transition_pending", None)
        if callable(transition):
            try:
                transition(ticker, state, reason="manual_review_resolve_terminal", metadata={"uuid": uuid, "queue_key": key}, side=pending_side)
            except TypeError:
                transition(ticker, state, reason="manual_review_resolve_terminal", metadata={"uuid": uuid, "queue_key": key})
        reconcile = getattr(self, "_reconcile_terminal_pending", None)
        if callable(reconcile):
            try:
                reconcile(ticker, pending)
            except Exception as exc:
                self.log(f"[WARN] [{ticker}] 수동검토 해제 후 reconcile 실패: {exc}")
        self._emit_order_lifecycle_event(
            "manual_review_resolved",
            ticker=ticker,
            uuid=uuid,
            session_id=int((pending or queued_pending).get("session_id", 0) or 0),
            state_from=str((pending or queued_pending).get("lifecycle_state", "manual_review")),
            state_to=state,
            reason="manual_review_resolve_terminal",
            source=str((pending or queued_pending).get("source", "")),
            metadata={"queue_key": key, "last_known_state": state},
        )
        self.log(f"✅ [{ticker}] 수동검토 해제 완료 (거래소 {state} 확인 → pending 정리)")
    else:
        self._emit_order_lifecycle_event(
            "manual_review_resolved",
            ticker=ticker,
            uuid=uuid,
            session_id=int((pending or queued_pending).get("session_id", 0) or 0),
            state_from=str((pending or queued_pending).get("lifecycle_state", "manual_review")),
            state_to=str((pending or queued_pending).get("lifecycle_state", "")),
            reason="manual_review_queue_resolved_pending_kept",
            source=str((pending or queued_pending).get("source", "")),
            metadata={"queue_key": key, "last_known_state": state or "unknown"},
        )
        warn_msg = f"[{ticker}] 수동검토 큐에서 제거했습니다 (pending 유지 — 거래소 상태: {state or '미확인'})"
        self.log(f"✅ {warn_msg}")
        _notify_or_fallback(
            self,
            "warning",
            "알림",
            f"{warn_msg}\n주문을 취소하려면 '취소 후 해제'를 사용하세요.",
            fallback=lambda: self.log(warn_msg),
        )
    self.refresh_manual_review_table()


def cancel_and_resolve_selected_manual_review(self):
    """'취소 후 해제': 거래소 취소 → terminal이면 reconcile → 큐 제거(ISSUE-003)."""
    key = self._selected_manual_review_key()
    if not key:
        _notify_or_fallback(self, "warning", "알림", "해제할 수동검토 항목을 선택해주세요.", fallback=lambda: QMessageBox.information(self, "알림", "해제할 수동검토 항목을 선택해주세요."))
        return
    resolved = _resolve_manual_review_payload(self, key)
    if resolved is None:
        return
    payload, ticker, uuid, pending = resolved
    pending_side = None
    if isinstance(pending, dict):
        pending_side = pending.get("side_group") or pending.get("side")
    queued_pending = dict(payload.get("pending", {}) or {})

    cancel_fn = getattr(self, "_api_cancel_order", None)
    if callable(cancel_fn) and uuid:
        try:
            cancel_fn(uuid)
        except Exception as exc:
            self.log(f"[WARN] [{ticker}] 수동검토 주문 취소 실패: {exc}")

    order = None
    safe_get = getattr(self, "_safe_get_order", None)
    if callable(safe_get) and uuid:
        try:
            order = safe_get(uuid)
        except Exception:
            order = None
    state = str((order or {}).get("state", "")).lower() if isinstance(order, dict) else ""

    _pop_manual_review_entry(self, key)
    if state in ("done", "cancel") and pending is not None:
        transition = getattr(self, "_transition_pending", None)
        if callable(transition):
            try:
                transition(ticker, state, reason="manual_review_cancel_resolve_terminal", metadata={"uuid": uuid, "queue_key": key}, side=pending_side)
            except TypeError:
                transition(ticker, state, reason="manual_review_cancel_resolve_terminal", metadata={"uuid": uuid, "queue_key": key})
        reconcile = getattr(self, "_reconcile_terminal_pending", None)
        if callable(reconcile):
            try:
                reconcile(ticker, pending)
            except Exception as exc:
                self.log(f"[WARN] [{ticker}] 취소 후 해제 reconcile 실패: {exc}")
        self.log(f"✅ [{ticker}] 주문 취소 후 해제 완료 (거래소 {state} 확인)")
    else:
        clear_if_uuid = getattr(getattr(self, "order_service", None), "clear_pending_if_uuid", None)
        cleared = False
        if callable(clear_if_uuid) and uuid:
            try:
                cleared = bool(clear_if_uuid(ticker, uuid))
            except Exception:
                cleared = False
        release = getattr(self, "_release_reserved_krw", None)
        if callable(release) and str(pending_side or "").upper() == "BUY":
            try:
                release(ticker)
            except Exception:
                pass
        self.log(f"✅ [{ticker}] 주문 취소 요청 후 해제 완료 (pending 정리: {cleared}, 거래소 상태: {state or '미확인'})")
    self._emit_order_lifecycle_event(
        "manual_review_resolved",
        ticker=ticker,
        uuid=uuid,
        session_id=int((pending or queued_pending).get("session_id", 0) or 0),
        state_from=str((pending or queued_pending).get("lifecycle_state", "manual_review")),
        state_to=state,
        reason="manual_review_cancel_resolved",
        source=str((pending or queued_pending).get("source", "")),
        metadata={"queue_key": key, "last_known_state": state or "unknown"},
    )
    self.refresh_manual_review_table()
