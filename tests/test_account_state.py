# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Tests for account state module."""

import pytest
from unittest.mock import Mock, AsyncMock
from src.account_state import AccountState
from src.models import Side, Position


@pytest.fixture
def account_state():
    """Create AccountState instance for testing"""
    return AccountState(
        rest_url="https://test.example.com/info",
        wallet_address="0x1234567890abcdef",
        start_equity=10000.0,
    )


def test_initialization(account_state):
    """Test AccountState initialization"""
    account = account_state.get_account()

    assert account.equity == 10000.0
    assert account.free_margin == 10000.0
    assert len(account.positions) == 0


@pytest.mark.asyncio
async def test_parse_state_basic(account_state):
    """Test parsing basic clearinghouse state"""
    data = {
        "marginSummary": {
            "accountValue": "12000.0",
            "totalMarginUsed": "2000.0",
        },
        "assetPositions": [],
    }

    await account_state._parse_state(data)
    account = account_state.get_account()

    assert account.equity == 12000.0
    assert account.free_margin == 10000.0  # 12000 - 2000


@pytest.mark.asyncio
async def test_parse_state_with_long_position(account_state):
    """Test parsing state with LONG position"""
    data = {
        "marginSummary": {
            "accountValue": "11000.0",
            "totalMarginUsed": "1000.0",
        },
        "assetPositions": [
            {
                "position": {
                    "coin": "BTC",
                    "szi": "0.5",  # Positive = LONG
                    "entryPx": "50000.0",
                    "leverage": {"value": "15"},
                    "unrealizedPnl": "500.0",
                }
            }
        ],
    }

    await account_state._parse_state(data)
    account = account_state.get_account()

    assert "BTC" in account.positions
    pos = account.positions["BTC"]
    assert pos.side == Side.LONG
    assert pos.size == 0.5
    assert pos.entry == 50000.0
    assert pos.leverage == 15
    assert pos.unrealized_pnl == 500.0


@pytest.mark.asyncio
async def test_parse_state_with_short_position(account_state):
    """Test parsing state with SHORT position"""
    data = {
        "marginSummary": {
            "accountValue": "10500.0",
            "totalMarginUsed": "800.0",
        },
        "assetPositions": [
            {
                "position": {
                    "coin": "ETH",
                    "szi": "-2.0",  # Negative = SHORT
                    "entryPx": "3000.0",
                    "leverage": {"value": "12"},
                    "unrealizedPnl": "-100.0",
                }
            }
        ],
    }

    await account_state._parse_state(data)
    account = account_state.get_account()

    assert "ETH" in account.positions
    pos = account.positions["ETH"]
    assert pos.side == Side.SHORT
    assert pos.size == 2.0  # Absolute value
    assert pos.entry == 3000.0
    assert pos.leverage == 12
    assert pos.unrealized_pnl == -100.0


@pytest.mark.asyncio
async def test_parse_state_multiple_positions(account_state):
    """Test parsing state with multiple positions"""
    data = {
        "marginSummary": {
            "accountValue": "15000.0",
            "totalMarginUsed": "3000.0",
        },
        "assetPositions": [
            {
                "position": {
                    "coin": "BTC",
                    "szi": "0.3",
                    "entryPx": "51000.0",
                    "leverage": {"value": "10"},
                    "unrealizedPnl": "300.0",
                }
            },
            {
                "position": {
                    "coin": "ETH",
                    "szi": "-1.5",
                    "entryPx": "3100.0",
                    "leverage": {"value": "15"},
                    "unrealizedPnl": "-50.0",
                }
            },
        ],
    }

    await account_state._parse_state(data)
    account = account_state.get_account()

    assert len(account.positions) == 2
    assert "BTC" in account.positions
    assert "ETH" in account.positions


@pytest.mark.asyncio
async def test_parse_state_zero_position_ignored(account_state):
    """Test that zero-size positions are ignored"""
    data = {
        "marginSummary": {
            "accountValue": "10000.0",
            "totalMarginUsed": "0.0",
        },
        "assetPositions": [
            {
                "position": {
                    "coin": "BTC",
                    "szi": "0.0",  # Zero size
                    "entryPx": "50000.0",
                    "leverage": {"value": "10"},
                    "unrealizedPnl": "0.0",
                }
            }
        ],
    }

    await account_state._parse_state(data)
    account = account_state.get_account()

    assert len(account.positions) == 0


@pytest.mark.asyncio
async def test_query_open_orders_tp_long(account_state):
    """Test querying TP order for LONG position"""
    # Setup position
    account_state._account.add_position(
        Position(
            symbol="BTC",
            side=Side.LONG,
            size=0.5,
            entry=50000.0,
            tp=0.0,
            sl=0.0,
            leverage=15,
        )
    )

    # Mock orders response
    orders = [
        {
            "coin": "BTC",
            "orderType": "Limit",
            "limitPx": "55000.0",  # Above entry = TP for LONG
            "triggerPx": "0",
        }
    ]

    mock_client = AsyncMock()
    mock_resp = AsyncMock()
    mock_resp.json.return_value = orders
    mock_resp.raise_for_status = Mock()
    mock_client.post.return_value = mock_resp

    await account_state._query_open_orders(mock_client)

    pos = account_state._account.positions["BTC"]
    assert pos.tp == 55000.0


@pytest.mark.asyncio
async def test_query_open_orders_sl_long(account_state):
    """Test querying SL order for LONG position"""
    # Setup position
    account_state._account.add_position(
        Position(
            symbol="BTC",
            side=Side.LONG,
            size=0.5,
            entry=50000.0,
            tp=0.0,
            sl=0.0,
            leverage=15,
        )
    )

    # Mock orders response
    orders = [
        {
            "coin": "BTC",
            "orderType": "Stop",
            "limitPx": "0",
            "triggerPx": "48000.0",  # Below entry = SL for LONG
        }
    ]

    mock_client = AsyncMock()
    mock_resp = AsyncMock()
    mock_resp.json.return_value = orders
    mock_resp.raise_for_status = Mock()
    mock_client.post.return_value = mock_resp

    await account_state._query_open_orders(mock_client)

    pos = account_state._account.positions["BTC"]
    assert pos.sl == 48000.0


@pytest.mark.asyncio
async def test_query_open_orders_tp_short(account_state):
    """Test querying TP order for SHORT position"""
    # Setup position
    account_state._account.add_position(
        Position(
            symbol="ETH",
            side=Side.SHORT,
            size=2.0,
            entry=3000.0,
            tp=0.0,
            sl=0.0,
            leverage=12,
        )
    )

    # Mock orders response
    orders = [
        {
            "coin": "ETH",
            "orderType": "Limit",
            "limitPx": "2800.0",  # Below entry = TP for SHORT
            "triggerPx": "0",
        }
    ]

    mock_client = AsyncMock()
    mock_resp = AsyncMock()
    mock_resp.json.return_value = orders
    mock_resp.raise_for_status = Mock()
    mock_client.post.return_value = mock_resp

    await account_state._query_open_orders(mock_client)

    pos = account_state._account.positions["ETH"]
    assert pos.tp == 2800.0


def test_manual_position_update(account_state):
    """Test manually updating a position"""
    pos = Position(
        symbol="BTC",
        side=Side.LONG,
        size=0.5,
        entry=50000.0,
        tp=55000.0,
        sl=48000.0,
        leverage=15,
    )

    account_state.update_position(pos)
    account = account_state.get_account()

    assert "BTC" in account.positions
    assert account.positions["BTC"].tp == 55000.0


def test_remove_position(account_state):
    """Test removing a position"""
    pos = Position(
        symbol="BTC",
        side=Side.LONG,
        size=0.5,
        entry=50000.0,
        tp=55000.0,
        sl=48000.0,
        leverage=15,
    )

    account_state.update_position(pos)
    assert "BTC" in account_state.get_account().positions

    account_state.remove_position("BTC")
    assert "BTC" not in account_state.get_account().positions
