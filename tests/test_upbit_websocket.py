"""Tests for Upbit WebSocket client and event handling."""

import json
import types

from upbit_autotrader.controllers.trading_parts.account_ops import (
    _handle_ws_indicator_event,
    _handle_ws_indicator_signal_event,
)
from upbit_autotrader.controllers.trading_parts.execution_flow_ops import (
    _handle_ws_order_event,
)
from upbit_autotrader.runtime.price_thread import PriceUpdateThread
from upbit_autotrader.services.order_service import UpbitOrderService
from upbit_autotrader.services.upbit_websocket import UpbitWebSocketClient


def test_websocket_subscribe_payload_public():
    client = UpbitWebSocketClient(markets=["KRW-BTC", "KRW-ETH"])
    payload_str = client._get_subscribe_payload()
    payload = json.loads(payload_str)
    assert len(payload) == 3
    assert "ticket" in payload[0]
    assert payload[1]["type"] == "ticker"
    assert "KRW-BTC" in payload[1]["codes"]
    assert payload[2]["format"] == "DEFAULT"


def test_websocket_subscribe_payload_private():
    client = UpbitWebSocketClient(
        access_key="fake_access",
        secret_key="fake_secret_key_32_bytes_long_minimum!!",
        markets=["KRW-BTC"],
    )
    payload_str = client._get_subscribe_payload()
    payload = json.loads(payload_str)
    types_subscribed = [p.get("type") for p in payload if "type" in p]
    assert "ticker" in types_subscribed
    assert "myOrder" in types_subscribed
    assert "myAsset" in types_subscribed


def test_websocket_on_message_ticker_and_myorder():
    ticker_events = []
    order_events = []

    client = UpbitWebSocketClient(
        on_ticker=lambda m, p, d: ticker_events.append((m, p)),
        on_my_order=lambda d: order_events.append(d),
    )

    # Ticker message
    ticker_msg = json.dumps({
        "type": "ticker",
        "code": "KRW-BTC",
        "trade_price": 95000000.0,
    }).encode("utf-8")
    client._on_message(None, ticker_msg)
    assert len(ticker_events) == 1
    assert ticker_events[0] == ("KRW-BTC", 95000000.0)

    # MyOrder message
    order_msg = json.dumps({
        "type": "myOrder",
        "code": "KRW-BTC",
        "uuid": "ws-order-uuid-1",
        "state": "trade",
        "price": 95000000.0,
    }).encode("utf-8")
    client._on_message(None, order_msg)
    assert len(order_events) == 1
    assert order_events[0]["uuid"] == "ws-order-uuid-1"


def test_handle_ws_order_event_transitions_pending():
    svc = UpbitOrderService()
    svc.mark_pending("KRW-BTC", "BUY", "order-uuid-999")

    transitions = []
    dirty_calls = []
    trader = types.SimpleNamespace(
        order_service=svc,
        _transition_pending=lambda t, s, reason="", **kwargs: transitions.append((t, s, reason)),
        _mark_reconciliation_dirty=lambda: dirty_calls.append(True),
    )

    event_data = {
        "type": "myOrder",
        "code": "KRW-BTC",
        "uuid": "order-uuid-999",
        "state": "done",
    }
    _handle_ws_order_event(trader, event_data)

    assert len(transitions) == 1
    assert transitions[0] == ("KRW-BTC", "done", "ws_myorder_done")
    assert len(dirty_calls) == 1


def test_handle_ws_order_event_prevented_marks_dirty_only():
    """SMP prevented (partial cut) keeps the order live; only REST re-check is forced."""
    svc = UpbitOrderService()
    svc.mark_pending("KRW-BTC", "BUY", "order-uuid-777")

    transitions = []
    dirty_calls = []
    trader = types.SimpleNamespace(
        order_service=svc,
        _transition_pending=lambda t, s, reason="", **kwargs: transitions.append((t, s, reason)),
        _mark_reconciliation_dirty=lambda: dirty_calls.append(True),
    )

    _handle_ws_order_event(trader, {
        "type": "myOrder",
        "code": "KRW-BTC",
        "uuid": "order-uuid-777",
        "state": "prevented",
        "smp_type": "cancel_maker",
        "prevented_volume": "0.001",
    })

    assert transitions == []
    assert len(dirty_calls) == 1
    assert svc.get_pending("KRW-BTC") is not None


def test_handle_ws_indicator_events_log_only():
    """Indicator value/signal events are logged without trading decisions."""
    logs = []
    trader = types.SimpleNamespace(log=lambda m: logs.append(m))

    _handle_ws_indicator_event(trader, {
        "type": "indicator",
        "codes": ["KRW-BTC"],
        "timeframe": "15m",
    })
    _handle_ws_indicator_signal_event(trader, {
        "type": "indicator_signal",
        "codes": ["KRW-BTC"],
        "timeframe": "60m",
    })

    assert any("15m" in m for m in logs)
    assert any("60m" in m for m in logs)

    # Non-dict payloads are ignored (intentionally off-contract calls)
    _handle_ws_indicator_event(trader, None)  # type: ignore[arg-type]
    _handle_ws_indicator_signal_event(trader, "bad")  # type: ignore[arg-type]
    assert len(logs) == 2


def test_price_thread_indicator_signals():
    """PriceUpdateThread exposes indicator signal relays (default: no traffic)."""
    thread = PriceUpdateThread()
    received_values = []
    received_signals = []

    thread.indicator_event_received.connect(lambda d: received_values.append(d))
    thread.indicator_signal_event_received.connect(lambda d: received_signals.append(d))

    thread._on_ws_indicator({"type": "indicator", "code": "KRW-BTC"})
    thread._on_ws_indicator_signal({"type": "indicator_signal", "code": "KRW-BTC"})
    assert len(received_values) == 1
    assert len(received_signals) == 1

    # Default subscriptions are empty (feature off unless configured)
    assert thread._indicator_subscriptions() == []
    assert thread._ws_info_client is None
