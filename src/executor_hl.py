# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Hyperliquid order execution using the official SDK."""

import asyncio
import logging
from functools import partial
from typing import Optional, Tuple
from urllib.parse import urlparse

from eth_account import Account as EthAccount
from hyperliquid.exchange import Exchange as HLExchange

from src.models import Position, Side

logger = logging.getLogger(__name__)


class HLExecutor:
    """Wrapper around Hyperliquid SDK with asyncio-friendly helpers."""

    def __init__(
        self,
        exchange_url: str,
        info_url: str,
        private_key: str,
        agent_name: str,
        *,
        exchange_client: Optional[HLExchange] = None,
        slippage: float = 0.02,
        timeout: float = 15.0,
        account_address: Optional[str] = None,
    ) -> None:
        self.agent_name = agent_name
        self.slippage = slippage
        self.timeout = timeout

        base_url = self._derive_base_url(exchange_url, info_url)

        if not private_key.startswith("0x"):
            private_key = "0x" + private_key
        self.account = EthAccount.from_key(private_key)
        self.wallet_address = self.account.address

        self.exchange = exchange_client or HLExchange(
            wallet=self.account,
            base_url=base_url,
            timeout=timeout,
            account_address=account_address,
        )

        logger.info(
            "Initialized Hyperliquid executor for %s (wallet %s)",
            agent_name,
            self.wallet_address,
        )

    # ------------------------------------------------------------------
    # Public API

    async def place_market_order(
        self,
        symbol: str,
        side: Side,
        size: float,
        reduce_only: bool = False,
    ) -> Optional[str]:
        """Submit IOC market order using SDK helpers."""

        is_buy = side == Side.LONG

        if reduce_only:
            call = partial(
                self.exchange.order,
                symbol,
                is_buy,
                size,
                self._slippage_price(symbol, is_buy),
                order_type={"limit": {"tif": "Ioc"}},
                reduce_only=True,
            )
        else:
            call = partial(
                self.exchange.market_open,
                symbol,
                is_buy,
                size,
                None,
                self.slippage,
            )

        result = await self._run_in_thread(call)
        order_id = self._extract_order_id(result)
        if order_id:
            logger.info(
                "%s: Market order accepted (%s %s %.4f -> oid=%s)",
                self.agent_name,
                symbol,
                side.value,
                size,
                order_id,
            )
            return order_id

        logger.warning("%s: Market order rejected: %s", self.agent_name, result)
        return None

    async def place_limit_order(
        self,
        symbol: str,
        side: Side,
        size: float,
        price: float,
        reduce_only: bool = True,
        post_only: bool = False,
    ) -> Optional[str]:
        """Place a standard GTC limit order (used for TP orders)."""

        tif = "Gtc" if not post_only else "Alo"
        call = partial(
            self.exchange.order,
            symbol,
            side == Side.LONG,
            size,
            price,
            {"limit": {"tif": tif}},
            reduce_only,
        )

        result = await self._run_in_thread(call)
        order_id = self._extract_order_id(result)
        if order_id:
            logger.info(
                "%s: Limit order accepted (%s %s %.4f @ %.2f -> oid=%s)",
                self.agent_name,
                symbol,
                side.value,
                size,
                price,
                order_id,
            )
            return order_id

        logger.warning("%s: Limit order rejected: %s", self.agent_name, result)
        return None

    async def place_stop_order(
        self,
        symbol: str,
        side: Side,
        size: float,
        trigger_price: float,
        reduce_only: bool = True,
    ) -> Optional[str]:
        """Place a stop-market order using trigger instructions (for SL)."""

        call = partial(
            self.exchange.order,
            symbol,
            side == Side.LONG,
            size,
            trigger_price,
            {
                "trigger": {
                    "triggerPx": trigger_price,
                    "isMarket": True,
                    "tpsl": "sl",
                }
            },
            reduce_only,
        )

        result = await self._run_in_thread(call)
        order_id = self._extract_order_id(result)
        if order_id:
            logger.info(
                "%s: Stop order accepted (%s %s %.4f trigger %.2f -> oid=%s)",
                self.agent_name,
                symbol,
                side.value,
                size,
                trigger_price,
                order_id,
            )
            return order_id

        logger.warning("%s: Stop order rejected: %s", self.agent_name, result)
        return None

    async def execute_trade_with_tpsl(
        self,
        symbol: str,
        side: Side,
        notional: float,
        leverage: int,
        tp_price: float,
        sl_price: float,
        current_price: float,
    ) -> Tuple[bool, Optional[Position]]:
        size = notional / current_price

        entry_oid = await self.place_market_order(symbol, side, size)
        if not entry_oid:
            logger.error("%s: Entry order failed, aborting trade", self.agent_name)
            return False, None

        exit_side = Side.SHORT if side == Side.LONG else Side.LONG

        tp_oid = await self.place_limit_order(
            symbol,
            exit_side,
            size,
            tp_price,
            reduce_only=True,
            post_only=False,
        )

        if not tp_oid:
            logger.error("%s: Failed to place TP order", self.agent_name)
            return False, None

        sl_oid = await self.place_stop_order(
            symbol,
            exit_side,
            size,
            sl_price,
            reduce_only=True,
        )

        if not sl_oid:
            logger.error("%s: Failed to place SL order", self.agent_name)
            return False, None

        position = Position(
            symbol=symbol,
            side=side,
            size=size,
            entry=current_price,
            tp=tp_price,
            sl=sl_price,
            leverage=leverage,
        )

        logger.info(
            "%s: Trade ready with TP/SL (entry oid=%s, tp oid=%s, sl oid=%s)",
            self.agent_name,
            entry_oid,
            tp_oid,
            sl_oid,
        )

        return True, position

    # ------------------------------------------------------------------
    # Internals

    async def _run_in_thread(self, func):
        return await asyncio.to_thread(func)

    def _slippage_price(self, symbol: str, is_buy: bool) -> float:
        return self.exchange._slippage_price(symbol, is_buy, self.slippage)  # pylint: disable=protected-access

    @staticmethod
    def _derive_base_url(exchange_url: str, info_url: str) -> str:
        candidate = exchange_url or info_url
        parsed = urlparse(candidate)
        return f"{parsed.scheme}://{parsed.netloc}"

    @staticmethod
    def _extract_order_id(response: dict) -> Optional[str]:
        try:
            statuses = response.get("response", {}).get("data", {}).get("statuses", [])
        except AttributeError:
            return None

        if not statuses:
            return None

        status = statuses[0]
        if "resting" in status and status["resting"].get("oid") is not None:
            return str(status["resting"]["oid"])
        if "trigger" in status and status["trigger"].get("oid") is not None:
            return str(status["trigger"]["oid"])
        if "error" in status:
            logger.debug("Order rejected with error payload: %s", status["error"])
        return None
