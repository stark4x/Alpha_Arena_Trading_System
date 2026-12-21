# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Hyperliquid user/order updates WebSocket listener.

Subscribes to user-specific streams (userFills, userNonFundingLedgerUpdates)
and the global orderUpdates channel, then triggers callbacks so the app can
refresh local state for strong consistency.
"""

import asyncio
import json
import logging
from typing import Callable, Dict, Optional, Any

import websockets

logger = logging.getLogger(__name__)


class OrderUpdates:
    """Manages WebSocket subscriptions for order/fill updates."""

    def __init__(
        self,
        wss_url: str,
        wallet_to_agent: Dict[str, str],
        on_wallet_event: Callable[[str, str, dict], Any],
    ) -> None:
        """
        Args:
            wss_url: Hyperliquid WS URL
            wallet_to_agent: mapping of wallet lowercase address -> agent name
            on_wallet_event: callback(wallet, agent_name, payload) invoked on updates
        """
        self.wss_url = wss_url
        self.wallet_to_agent = {k.lower(): v for k, v in wallet_to_agent.items()}
        self.on_wallet_event = on_wallet_event
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._task: Optional[asyncio.Task] = None
        self._running = False

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._loop())
        logger.info("OrderUpdates: started")

    async def stop(self) -> None:
        self._running = False
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("OrderUpdates: stopped")

    async def _loop(self) -> None:
        while self._running:
            try:
                async with websockets.connect(self.wss_url) as ws:
                    self._ws = ws
                    logger.info("OrderUpdates: WS connected")

                    # Subscribe global order updates (optional useful context)
                    await ws.send(
                        json.dumps(
                            {"method": "subscribe", "subscription": {"type": "orderUpdates"}}
                        )
                    )

                    # Subscribe user-specific channels
                    for wallet in self.wallet_to_agent.keys():
                        # userFills stream
                        await ws.send(
                            json.dumps(
                                {
                                    "method": "subscribe",
                                    "subscription": {"type": "userFills", "user": wallet},
                                }
                            )
                        )
                        # ledger updates (non-funding)
                        await ws.send(
                            json.dumps(
                                {
                                    "method": "subscribe",
                                    "subscription": {
                                        "type": "userNonFundingLedgerUpdates",
                                        "user": wallet,
                                    },
                                }
                            )
                        )

                    async for msg in ws:
                        await self._handle_message(msg)

            except websockets.exceptions.WebSocketException as e:
                logger.warning(f"OrderUpdates: WS error {e}, reconnecting in 5s")
                await asyncio.sleep(5)
            except Exception as e:
                logger.error(f"OrderUpdates: unexpected error {e}")
                await asyncio.sleep(5)

    async def _handle_message(self, msg: str) -> None:
        try:
            if isinstance(msg, (bytes, bytearray)):
                msg = msg.decode("utf-8")
            data = json.loads(msg)
            channel = data.get("channel")

            if channel == "userFills":
                payload = data.get("data", {})
                wallet = payload.get("user", "").lower()
                agent = self.wallet_to_agent.get(wallet)
                if agent:
                    await self._call_callback(wallet, agent, payload)

            elif channel == "userNonFundingLedgerUpdates":
                payload = data.get("data", {})
                wallet = payload.get("user", "").lower()
                agent = self.wallet_to_agent.get(wallet)
                if agent:
                    await self._call_callback(wallet, agent, payload)

            # orderUpdates is global, you may handle if needed

        except Exception as e:
            logger.debug(f"OrderUpdates: handle message error {e}")

    async def _call_callback(self, wallet: str, agent: str, payload: dict) -> None:
        try:
            res = self.on_wallet_event(wallet, agent, payload)
            if asyncio.iscoroutine(res):
                await res
        except Exception as e:
            logger.debug(f"OrderUpdates: callback error {e}")
