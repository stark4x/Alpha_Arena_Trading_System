# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Tests for the Hyperliquid executor wrapper."""

import pytest

from src.executor_hl import HLExecutor
from src.models import Side


class DummyExchange:
    """Simple synchronous stand-in for the Hyperliquid SDK."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.market_open_calls = []
        self.order_calls = []
        self.slippage_requests = []

    def market_open(self, symbol, is_buy, size, px=None, slippage=0.02, cloid=None, builder=None):
        self.market_open_calls.append(
            {
                "symbol": symbol,
                "is_buy": is_buy,
                "size": size,
                "px": px,
                "slippage": slippage,
            }
        )
        return self.responses.pop(0)

    def order(
        self,
        symbol,
        is_buy,
        size,
        limit_px,
        order_type,
        reduce_only=False,
        cloid=None,
        builder=None,
    ):
        self.order_calls.append(
            {
                "symbol": symbol,
                "is_buy": is_buy,
                "size": size,
                "limit_px": limit_px,
                "order_type": order_type,
                "reduce_only": reduce_only,
            }
        )
        return self.responses.pop(0)

    def _slippage_price(self, symbol, is_buy, slippage):
        self.slippage_requests.append(
            {
                "symbol": symbol,
                "is_buy": is_buy,
                "slippage": slippage,
            }
        )
        # Return dummy price
        return 999.0


def _ok_resting(oid):
    return {
        "status": "ok",
        "response": {"data": {"statuses": [{"resting": {"oid": oid}}]}},
    }


def _ok_trigger(oid):
    return {
        "status": "ok",
        "response": {"data": {"statuses": [{"trigger": {"oid": oid}}]}},
    }


@pytest.mark.asyncio
async def test_place_market_order_success():
    exchange = DummyExchange([_ok_resting(123)])
    executor = HLExecutor(
        exchange_url="https://api.hyperliquid-testnet.xyz/exchange",
        info_url="https://api.hyperliquid-testnet.xyz/info",
        private_key="0x" + "1" * 64,
        agent_name="agent",
        exchange_client=exchange,
    )

    oid = await executor.place_market_order("BTC", Side.LONG, 1.0)

    assert oid == "123"
    assert exchange.market_open_calls[0]["symbol"] == "BTC"
    assert exchange.market_open_calls[0]["is_buy"] is True


@pytest.mark.asyncio
async def test_place_limit_order_success():
    exchange = DummyExchange([_ok_resting(456)])
    executor = HLExecutor(
        exchange_url="https://api.hyperliquid-testnet.xyz/exchange",
        info_url="https://api.hyperliquid-testnet.xyz/info",
        private_key="0x" + "2" * 64,
        agent_name="agent",
        exchange_client=exchange,
    )

    oid = await executor.place_limit_order("ETH", Side.SHORT, 2.5, 1800.0)

    assert oid == "456"
    call = exchange.order_calls[0]
    assert call["symbol"] == "ETH"
    assert call["is_buy"] is False
    assert call["reduce_only"] is True
    assert call["order_type"] == {"limit": {"tif": "Gtc"}}


@pytest.mark.asyncio
async def test_place_stop_order_uses_trigger_response():
    exchange = DummyExchange([_ok_trigger(789)])
    executor = HLExecutor(
        exchange_url="https://api.hyperliquid-testnet.xyz/exchange",
        info_url="https://api.hyperliquid-testnet.xyz/info",
        private_key="0x" + "3" * 64,
        agent_name="agent",
        exchange_client=exchange,
    )

    oid = await executor.place_stop_order("SOL", Side.SHORT, 0.5, 120.0)

    assert oid == "789"
    call = exchange.order_calls[0]
    assert call["order_type"] == {"trigger": {"triggerPx": 120.0, "isMarket": True, "tpsl": "sl"}}


@pytest.mark.asyncio
async def test_execute_trade_with_tpsl_success():
    responses = [_ok_resting(1), _ok_resting(2), _ok_trigger(3)]
    exchange = DummyExchange(responses)
    executor = HLExecutor(
        exchange_url="https://api.hyperliquid-testnet.xyz/exchange",
        info_url="https://api.hyperliquid-testnet.xyz/info",
        private_key="0x" + "4" * 64,
        agent_name="agent",
        exchange_client=exchange,
    )

    success, position = await executor.execute_trade_with_tpsl(
        symbol="BTC",
        side=Side.LONG,
        notional=1000.0,
        leverage=15,
        tp_price=35000.0,
        sl_price=31000.0,
        current_price=32000.0,
    )

    assert success is True
    assert position is not None
    assert len(exchange.market_open_calls) == 1
    assert len(exchange.order_calls) == 2


@pytest.mark.asyncio
async def test_execute_trade_with_tpsl_fails_when_tp_rejected():
    responses = [_ok_resting(1), {"status": "error"}]
    exchange = DummyExchange(responses)
    executor = HLExecutor(
        exchange_url="https://api.hyperliquid-testnet.xyz/exchange",
        info_url="https://api.hyperliquid-testnet.xyz/info",
        private_key="0x" + "5" * 64,
        agent_name="agent",
        exchange_client=exchange,
    )

    success, position = await executor.execute_trade_with_tpsl(
        symbol="ETH",
        side=Side.SHORT,
        notional=1500.0,
        leverage=12,
        tp_price=1800.0,
        sl_price=2200.0,
        current_price=2000.0,
    )

    assert success is False
    assert position is None
