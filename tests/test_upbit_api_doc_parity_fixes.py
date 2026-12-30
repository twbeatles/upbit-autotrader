"""문서 대조로 발견한 API 규격 불일치 회귀 테스트."""
from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from upbit_autotrader.services.upbit_client import UpbitRestClient
from upbit_autotrader.services.upbit_websocket import UpbitWebSocketClient


def _client():
    return UpbitRestClient(access_key="acc", secret_key="sec")


def test_deposit_address_uses_official_path_with_net_type():
    client = _client()
    with patch.object(client, "_request", return_value={"currency": "BTC"}) as m:
        assert client.get_deposit_address("BTC", net_type="BTC") == {"currency": "BTC"}
        args, kwargs = m.call_args
        assert args == ("GET", "/v1/deposits/coin_address")
        assert kwargs["params"] == {"currency": "BTC", "net_type": "BTC"}
    assert client.get_deposit_address("") is None


def test_deposit_addresses_list_endpoint():
    client = _client()
    with patch.object(client, "_request", return_value=[]) as m:
        assert client.get_deposit_addresses() == []
        args, _ = m.call_args
        assert args[1] == "/v1/deposits/coin_addresses"


def test_deposits_withdraws_support_official_filters():
    client = _client()
    with patch.object(client, "_request", return_value=[]) as m:
        client.get_deposits(currency="KRW-BTC", state="ACCEPTED", uuids=["u1"], txids=["t1"])
        _, kwargs = m.call_args
        assert kwargs["params"]["currency"] == "BTC"
        assert kwargs["params"]["state"] == "ACCEPTED"
        assert kwargs["params"]["uuids[]"] == ["u1"]
        assert kwargs["params"]["txids[]"] == ["t1"]
    with patch.object(client, "_request", return_value=[]) as m:
        client.get_withdraws(currency="BTC", state="DONE", limit=5)
        _, kwargs = m.call_args
        assert kwargs["params"]["state"] == "DONE"
        assert kwargs["params"]["limit"] == 5


def test_open_orders_states_and_default_desc():
    client = _client()
    with patch.object(client, "_request", return_value=[]) as m:
        client.get_open_orders(market="KRW-BTC", state=None, states=["wait", "watch"])
        _, kwargs = m.call_args
        assert kwargs["params"]["states[]"] == ["wait", "watch"]
        assert "state" not in kwargs["params"]
        assert kwargs["params"]["order_by"] == "desc"
    with pytest.raises(ValueError, match="cannot be specified simultaneously"):
        client.get_open_orders(state="wait", states=["wait"])


def test_orders_by_uuids_mutual_exclusion_and_limits():
    client = _client()
    with pytest.raises(ValueError, match="cannot be specified simultaneously"):
        client.get_orders_by_uuids(uuids=["a"], identifiers=["b"])
    with pytest.raises(ValueError, match="cannot exceed 100"):
        client.get_orders_by_uuids(uuids=[f"u{i}" for i in range(101)])
    with patch.object(client, "_request", return_value=[]):
        assert client.get_orders_by_uuids(uuids=[]) == []
        assert client.get_orders_by_uuids() == []


def test_cancel_orders_by_uuids_mutual_exclusion_and_limits():
    client = _client()
    with pytest.raises(ValueError, match="cannot be specified simultaneously"):
        client.cancel_orders_by_uuids(uuids=["a"], identifiers=["b"])
    with pytest.raises(ValueError, match="cannot exceed 20"):
        client.cancel_orders_by_uuids(uuids=[f"u{i}" for i in range(21)])
    with patch.object(client, "_request", return_value=[]):
        assert client.cancel_orders_by_uuids() == []


def test_closed_orders_cursor_passthrough():
    client = _client()
    with patch.object(client, "_request", return_value=[]) as m:
        client.get_closed_orders(market="KRW-BTC", limit=50, cursor="cur-1")
        _, kwargs = m.call_args
        assert kwargs["params"]["cursor"] == "cur-1"
        assert kwargs["params"]["limit"] == 50


def test_get_tickers_chunks_large_market_list():
    client = _client()
    markets = [f"KRW-{i:03d}" for i in range(250)]
    calls = []

    def _fake_request(method, path, params=None, rate_group=None, auth=None):
        assert params is not None
        calls.append(params["markets"])
        return [{"market": m, "trade_price": 1.0} for m in params["markets"].split(",")]

    with patch.object(client, "_request", side_effect=_fake_request):
        rows = client.get_tickers(markets)
    assert len(calls) == 2
    assert len(rows) == 250


def test_candle_ws_payload_and_dispatch():
    received = []
    client = UpbitWebSocketClient(
        markets=["KRW-BTC"],
        on_candle=lambda d: received.append(d),
        candle_subscriptions=[{"unit": "15m", "codes": ["KRW-BTC"]}],
    )
    payload = json.loads(client._get_subscribe_payload())
    assert any(p.get("type") == "candle.15m" for p in payload)
    client._on_message(None, json.dumps({"type": "candle.1m", "code": "KRW-BTC"}))
    assert len(received) == 1
    with pytest.raises(ValueError, match="Unsupported candle unit"):
        UpbitWebSocketClient._build_candle_field({"unit": "99m", "codes": ["KRW-BTC"]})
