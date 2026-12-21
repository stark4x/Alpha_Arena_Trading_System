# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Tests for market data module"""

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock
from src.market_data import MarketData
from src.models import Symbol


@pytest.fixture
def market_data():
    """Create MarketData instance for testing"""
    return MarketData(
        wss_url="wss://test.example.com/ws",
        rest_url="https://test.example.com/info",
        symbols=[Symbol.BTC, Symbol.ETH],
    )


@pytest.mark.asyncio
async def test_snapshot_initialization(market_data):
    """Test that snapshot is initialized with zeros"""
    snapshot = market_data.snapshot()

    assert snapshot.prices[Symbol.BTC] == 0.0
    assert snapshot.prices[Symbol.ETH] == 0.0
    assert snapshot.timestamp > 0


@pytest.mark.asyncio
async def test_update_price(market_data):
    """Test manual price update"""
    market_data._update_price(Symbol.BTC, 50000.0)

    snapshot = market_data.snapshot()
    assert snapshot.prices[Symbol.BTC] == 50000.0
    assert snapshot.prices[Symbol.ETH] == 0.0


@pytest.mark.asyncio
async def test_update_multiple_prices(market_data):
    """Test updating multiple prices"""
    market_data._update_price(Symbol.BTC, 50000.0)
    market_data._update_price(Symbol.ETH, 3000.0)

    snapshot = market_data.snapshot()
    assert snapshot.prices[Symbol.BTC] == 50000.0
    assert snapshot.prices[Symbol.ETH] == 3000.0


@pytest.mark.asyncio
async def test_parse_ws_message(market_data):
    """Test WebSocket message parsing"""
    # Simulate allMids message
    message = {
        "channel": "allMids",
        "data": {
            "mids": {
                "BTC": "50000.5",
                "ETH": "3000.25",
            }
        },
    }

    market_data._parse_ws_message(message)

    snapshot = market_data.snapshot()
    assert snapshot.prices[Symbol.BTC] == 50000.5
    assert snapshot.prices[Symbol.ETH] == 3000.25


@pytest.mark.asyncio
async def test_parse_ws_message_partial(market_data):
    """Test parsing message with only some symbols"""
    # Only BTC in message
    message = {
        "channel": "allMids",
        "data": {
            "mids": {
                "BTC": "51000.0",
            }
        },
    }

    market_data._update_price(Symbol.ETH, 3000.0)  # Set initial
    market_data._parse_ws_message(message)

    snapshot = market_data.snapshot()
    assert snapshot.prices[Symbol.BTC] == 51000.0
    assert snapshot.prices[Symbol.ETH] == 3000.0  # Unchanged


@pytest.mark.asyncio
async def test_parse_ws_message_invalid(market_data):
    """Test parsing invalid message doesn't crash"""
    invalid_messages = [
        {},
        {"channel": "other"},
        {"channel": "allMids"},
        {"channel": "allMids", "data": {}},
        {"channel": "allMids", "data": {"mids": None}},
    ]

    for msg in invalid_messages:
        market_data._parse_ws_message(msg)  # Should not raise


@pytest.mark.asyncio
async def test_refresh_with_mock_api(market_data):
    """Test refresh with mocked REST API"""
    mock_response = {
        "BTC": {"mid": "52000.0"},
        "ETH": {"mid": "3100.0"},
    }

    with patch("httpx.AsyncClient") as mock_client:
        mock_instance = AsyncMock()
        mock_client.return_value.__aenter__.return_value = mock_instance

        mock_resp = AsyncMock()
        mock_resp.json.return_value = mock_response
        mock_resp.raise_for_status = Mock()
        mock_instance.post.return_value = mock_resp

        await market_data.refresh()

        snapshot = market_data.snapshot()
        assert snapshot.prices[Symbol.BTC] == 52000.0
        assert snapshot.prices[Symbol.ETH] == 3100.0


@pytest.mark.asyncio
async def test_snapshot_thread_safety(market_data):
    """Test that snapshot is thread-safe"""
    # Update prices
    market_data._update_price(Symbol.BTC, 50000.0)

    # Get multiple snapshots concurrently
    snapshots = await asyncio.gather(
        asyncio.to_thread(market_data.snapshot),
        asyncio.to_thread(market_data.snapshot),
        asyncio.to_thread(market_data.snapshot),
    )

    # All should have same data
    for snapshot in snapshots:
        assert snapshot.prices[Symbol.BTC] == 50000.0


def test_symbol_enum_values():
    """Test that Symbol enum has expected values"""
    assert Symbol.BTC.value == "BTC"
    assert Symbol.ETH.value == "ETH"
    assert Symbol.SOL.value == "SOL"
    assert Symbol.XRP.value == "XRP"
    assert Symbol.DOGE.value == "DOGE"
    assert Symbol.BNB.value == "BNB"


def test_symbol_enum_from_string():
    """Test creating Symbol from string"""
    assert Symbol("BTC") == Symbol.BTC
    assert Symbol("ETH") == Symbol.ETH

    with pytest.raises(ValueError):
        Symbol("INVALID")
