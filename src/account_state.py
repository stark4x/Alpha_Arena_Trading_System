# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Account state management for Hyperliquid"""

import asyncio
import logging
from typing import Optional, Dict, Any

import httpx

from src.models import Account, Position, Side

logger = logging.getLogger(__name__)


class AccountState:
    """
    Manages account state for a single agent.

    Queries balance, margin, and positions from Hyperliquid.
    """

    def __init__(
        self,
        rest_url: str,
        wallet_address: str,
        start_equity: float = 10000.0,
    ):
        """
        Initialize account state manager.

        Args:
            rest_url: Hyperliquid REST API URL
            wallet_address: Wallet address to query
            start_equity: Initial equity (for tracking)
        """
        self.rest_url = rest_url
        self.wallet_address = wallet_address
        self.start_equity = start_equity

        # Current account state
        self._account = Account(
            equity=start_equity,
            free_margin=start_equity,
            positions={},
        )

    async def refresh(self) -> Account:
        """
        Refresh account state from Hyperliquid API.

        Returns:
            Updated Account object
        """
        try:
            async with httpx.AsyncClient() as client:
                # Query user state
                response = await client.post(
                    self.rest_url,
                    json={
                        "type": "clearinghouseState",
                        "user": self.wallet_address,
                    },
                    timeout=10.0,
                )
                response.raise_for_status()
                data = response.json()
                if asyncio.iscoroutine(data):
                    data = await data

                # Parse response
                await self._parse_state(data)

                # Query open orders to get TP/SL prices
                await self._query_open_orders(client)

                logger.debug(
                    f"Refreshed account: equity=${self._account.equity:.2f}, "
                    f"free_margin=${self._account.free_margin:.2f}, "
                    f"positions={len(self._account.positions)}"
                )

                return self._account

        except Exception as e:
            logger.error(f"Error refreshing account state: {e}")
            # Return last known state
            return self._account

    async def _parse_state(self, data: Dict[str, Any]) -> None:
        """Parse clearinghouse state response"""
        try:
            if asyncio.iscoroutine(data):
                data = await data

            # Extract margin summary
            margin_summary = data.get("marginSummary", {})
            self._account.equity = self._to_float(
                margin_summary.get("accountValue"),
                default=self.start_equity,
            )

            # Total margin used
            total_margin_used = self._to_float(margin_summary.get("totalMarginUsed"))
            self._account.free_margin = self._account.equity - total_margin_used

            # Extract positions
            positions = {}
            asset_positions = data.get("assetPositions", [])

            for pos_data in asset_positions or []:
                position = pos_data.get("position", {})
                coin = self._normalize_symbol(position.get("coin"))

                # Skip if no position
                size = self._to_float(position.get("szi"))
                if size == 0:
                    continue

                # Determine side
                side = Side.LONG if size > 0 else Side.SHORT
                size = abs(size)

                # Entry price
                entry = self._to_float(position.get("entryPx"))

                # Leverage
                leverage_raw = position.get("leverage", {})
                leverage_value = 10
                if isinstance(leverage_raw, dict):
                    leverage_value = self._to_int(leverage_raw.get("value"), default=10)
                else:
                    leverage_value = self._to_int(leverage_raw, default=10)

                # UPL
                upl = self._to_float(position.get("unrealizedPnl"))

                # Note: TP/SL will be updated from open orders query
                positions[coin] = Position(
                    symbol=coin,
                    side=side,
                    size=size,
                    entry=entry,
                    tp=0.0,  # Will be updated from orders
                    sl=0.0,  # Will be updated from orders
                    leverage=leverage_value,
                    unrealized_pnl=upl,
                )

            self._account.positions = positions

        except Exception as e:
            logger.error(f"Error parsing account state: {e}")

    async def _query_open_orders(self, client: httpx.AsyncClient) -> None:
        """
        Query open orders and update TP/SL prices for positions.

        Args:
            client: HTTP client to use
        """
        try:
            # Prefer frontendOpenOrders (includes orderType/triggerPx),
            # fall back to openOrders for compatibility.
            try:
                response = await client.post(
                    self.rest_url,
                    json={
                        "type": "frontendOpenOrders",
                        "user": self.wallet_address,
                    },
                    timeout=10.0,
                )
                response.raise_for_status()
                orders = response.json()
                if asyncio.iscoroutine(orders):
                    orders = await orders
            except Exception:
                response = await client.post(
                    self.rest_url,
                    json={
                        "type": "openOrders",
                        "user": self.wallet_address,
                    },
                    timeout=10.0,
                )
                response.raise_for_status()
                orders = response.json()
                if asyncio.iscoroutine(orders):
                    orders = await orders
            if asyncio.iscoroutine(orders):
                orders = await orders

            if isinstance(orders, dict):
                # Support payloads that wrap orders under a key
                orders = orders.get("orders", [])

            # Process orders to find TP/SL
            for order in orders or []:
                coin = self._normalize_symbol(order.get("coin"))
                if coin not in self._account.positions:
                    continue

                position = self._account.positions[coin]
                order_type = order.get("orderType", "")
                limit_px = self._to_float(order.get("limitPx"))
                trigger_px = self._to_float(order.get("triggerPx"))

                # Identify TP/SL orders
                # TP: limit order in profit direction
                # SL: stop order in loss direction
                if order_type == "Limit" and limit_px > 0:
                    # For LONG: TP is above entry
                    # For SHORT: TP is below entry
                    if position.side == Side.LONG and limit_px > position.entry:
                        position.tp = limit_px
                    elif position.side == Side.SHORT and limit_px < position.entry:
                        position.tp = limit_px

                elif "Stop" in order_type and trigger_px > 0:
                    # For LONG: SL is below entry
                    # For SHORT: SL is above entry
                    if position.side == Side.LONG and trigger_px < position.entry:
                        position.sl = trigger_px
                    elif position.side == Side.SHORT and trigger_px > position.entry:
                        position.sl = trigger_px

            logger.debug(f"Updated TP/SL from {len(orders)} open orders")

        except Exception as e:
            logger.warning(f"Error querying open orders: {e}")

    def get_account(self) -> Account:
        """
        Get current account state (cached).

        Returns:
            Account object
        """
        return self._account

    def update_position(self, position: Position) -> None:
        """
        Manually update a position (for tracking TP/SL).

        Args:
            position: Position to add/update
        """
        self._account.add_position(position)

    def remove_position(self, symbol: str) -> None:
        """
        Remove a position.

        Args:
            symbol: Symbol to remove
        """
        self._account.remove_position(symbol)

    # ------------------------------------------------------------------
    # Helpers

    @staticmethod
    def _to_float(value: Any, default: float = 0.0) -> float:
        try:
            if value is None:
                return default
            return float(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _to_int(value: Any, default: int = 0) -> int:
        try:
            if value is None:
                return default
            return int(float(value))
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _normalize_symbol(symbol: Optional[str]) -> str:
        """Normalize a coin symbol as returned by Hyperliquid.

        Hyperliquid symbols are case-sensitive (e.g. ``BTC`` vs ``xyz:TSLA``),
        and the same strings are used in REST responses and WebSocket streams.
        We therefore preserve the original casing so that account positions,
        market data, and model actions can all reference symbols consistently.
        """
        if not symbol:
            return ""
        return str(symbol)
