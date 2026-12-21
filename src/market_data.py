# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Market data collection from Hyperliquid"""

import asyncio
import json
import time
from typing import Dict, Optional, Union

import websockets
import httpx
import logging

from src.models import MarketSnapshot, Symbol

logger = logging.getLogger(__name__)


class MarketData:
    """
    Manages market data collection from Hyperliquid.

    Uses WebSocket for real-time updates with REST API fallback.
    """

    def __init__(
        self,
        wss_url: str,
        rest_url: str,
        symbols: list[str],
    ):
        """
        Initialize market data collector.

        Args:
            wss_url: WebSocket URL
            rest_url: REST API URL
            symbols: List of symbols to track
        """
        self.wss_url = wss_url
        self.rest_url = rest_url
        self.symbols = [self._normalize_symbol(s) for s in symbols]

        # Current snapshot
        now = time.time()
        self._snapshot = MarketSnapshot(
            prices={symbol: 0.0 for symbol in self.symbols},
            changes_24h={symbol: 0.0 for symbol in self.symbols},
            volumes_24h={symbol: 0.0 for symbol in self.symbols},
            timestamp=now,
            returns_5m={symbol: 0.0 for symbol in self.symbols},
            returns_15m={symbol: 0.0 for symbol in self.symbols},
            volumes_5m={symbol: 0.0 for symbol in self.symbols},
            volumes_15m={symbol: 0.0 for symbol in self.symbols},
            volumes_1h={symbol: 0.0 for symbol in self.symbols},
            funding={symbol: 0.0 for symbol in self.symbols},
            open_interest={symbol: 0.0 for symbol in self.symbols},
        )
        self._lock = asyncio.Lock()

        # In-memory price history for short-term structure analysis
        # symbol -> list[(timestamp, price)]
        self._price_history: Dict[str, list[tuple[float, float]]] = {
            symbol: [] for symbol in self.symbols
        }

        # In-memory 24h volume history to approximate short-term volumes
        # symbol -> list[(timestamp, volume24h)]
        self._volume_history: Dict[str, list[tuple[float, float]]] = {
            symbol: [] for symbol in self.symbols
        }

        # In-memory open interest history to approximate OI trends
        # symbol -> list[(timestamp, openInterest)]
        self._oi_history: Dict[str, list[tuple[float, float]]] = {
            symbol: [] for symbol in self.symbols
        }

        # WebSocket connection
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._ws_task: Optional[asyncio.Task] = None
        self._running = False

    async def start(self) -> None:
        """Start market data collection"""
        self._running = True

        # Initial fetch via REST
        await self._fetch_rest()

        # Start WebSocket task
        self._ws_task = asyncio.create_task(self._ws_loop())
        logger.info("Market data collection started")

    async def stop(self) -> None:
        """Stop market data collection"""
        self._running = False

        if self._ws:
            await self._ws.close()

        if self._ws_task:
            self._ws_task.cancel()
            try:
                await self._ws_task
            except asyncio.CancelledError:
                pass

        logger.info("Market data collection stopped")

    async def _ws_loop(self) -> None:
        """WebSocket connection loop with auto-reconnect"""
        while self._running:
            try:
                async with websockets.connect(self.wss_url) as ws:
                    self._ws = ws
                    logger.info("WebSocket connected")

                    # Subscribe to all mids
                    await ws.send(
                        json.dumps({"method": "subscribe", "subscription": {"type": "allMids"}})
                    )

                    # Receive loop
                    async for message in ws:
                        await self._handle_ws_message(message)

            except websockets.exceptions.WebSocketException as e:
                logger.warning(f"WebSocket error: {e}, reconnecting in 5s...")
                await asyncio.sleep(5)
            except Exception as e:
                logger.error(f"Unexpected WebSocket error: {e}")
                await asyncio.sleep(5)

    async def _handle_ws_message(self, message: str) -> None:
        """Handle incoming WebSocket message"""
        try:
            if isinstance(message, (bytes, bytearray)):
                message = message.decode("utf-8")

            data = json.loads(message)

            updates = self._extract_ws_updates(data)
            if updates:
                async with self._lock:
                    self._apply_price_updates(updates)
                logger.debug(f"Updated prices via WS: {self._snapshot.prices}")

            changes = self._extract_ws_changes(data)
            if changes:
                async with self._lock:
                    self._apply_change_updates(changes)

        except Exception as e:
            logger.error(f"Error handling WS message: {e}")

    def snapshot(self) -> MarketSnapshot:
        """
        Get current market snapshot.

        Returns:
            MarketSnapshot with current prices
        """
        # Return a copy to avoid race conditions
        return MarketSnapshot(
            prices=self._snapshot.prices.copy(),
            changes_24h=self._snapshot.changes_24h.copy(),
            volumes_24h=self._snapshot.volumes_24h.copy(),
            timestamp=self._snapshot.timestamp,
            returns_5m=self._snapshot.returns_5m.copy(),
            returns_15m=self._snapshot.returns_15m.copy(),
            volumes_5m=self._snapshot.volumes_5m.copy(),
            volumes_15m=self._snapshot.volumes_15m.copy(),
            volumes_1h=self._snapshot.volumes_1h.copy(),
            funding=self._snapshot.funding.copy(),
            open_interest=self._snapshot.open_interest.copy(),
            oi_change_1h=self._snapshot.oi_change_1h.copy(),
            oi_change_4h=self._snapshot.oi_change_4h.copy(),
        )

    async def get_snapshot_async(self) -> MarketSnapshot:
        """
        Get current market snapshot (async version with lock).

        Returns:
            MarketSnapshot with current prices
        """
        async with self._lock:
            return self.snapshot()

    async def refresh(self) -> None:
        """Force refresh market data via REST"""
        await self._fetch_rest()

    async def update_asset_contexts(self) -> None:
        """Fetch perpetual asset contexts (funding, OI, volumes) via metaAndAssetCtxs."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.rest_url,
                    json={"type": "metaAndAssetCtxs"},
                    timeout=10.0,
                )
                response.raise_for_status()
                data = response.json()
                if asyncio.iscoroutine(data):
                    data = await data

            if not isinstance(data, list) or len(data) != 2:
                logger.debug("Unexpected metaAndAssetCtxs payload shape")
                return

            universe = data[0].get("universe", []) or []
            ctxs = data[1] or []
            if not isinstance(universe, list) or not isinstance(ctxs, list):
                return

            # Build mapping from coin name -> ctx dict
            mapping: Dict[str, Dict] = {}
            for asset, ctx in zip(universe, ctxs):
                name = asset.get("name")
                if not isinstance(name, str):
                    continue
                mapping[self._normalize_symbol(name)] = ctx

            now = time.time()
            async with self._lock:
                self._snapshot.timestamp = now
                for symbol in self.symbols:
                    ctx = mapping.get(symbol)
                    if not isinstance(ctx, dict):
                        continue

                    # Funding
                    if "funding" in ctx:
                        try:
                            self._snapshot.funding[symbol] = float(ctx["funding"])
                        except (TypeError, ValueError):
                            pass

                    # Open interest and its history (for OI trend features)
                    if "openInterest" in ctx:
                        try:
                            oi_val = float(ctx["openInterest"])
                            self._snapshot.open_interest[symbol] = oi_val
                            history = self._oi_history.setdefault(symbol, [])
                            history.append((now, oi_val))
                            # Keep up to 4 hours of history
                            cutoff = now - 14400.0
                            while history and history[0][0] < cutoff:
                                history.pop(0)
                        except (TypeError, ValueError):
                            pass

                    # 24h notional volume (dayNtlVlm) and its history, used for
                    # the 24h liquidity feature and approximate intraday volumes.
                    if "dayNtlVlm" in ctx:
                        try:
                            vol24 = float(ctx["dayNtlVlm"])
                            self._snapshot.volumes_24h[symbol] = vol24
                            v_hist = self._volume_history.setdefault(symbol, [])
                            v_hist.append((now, vol24))
                            cutoff = now - 3600.0
                            while v_hist and v_hist[0][0] < cutoff:
                                v_hist.pop(0)
                        except (TypeError, ValueError):
                            pass
                # After updating volume history, recompute approximate short-term volumes
                self._snapshot.volumes_5m = self._compute_volumes(horizon_sec=300.0)
                self._snapshot.volumes_15m = self._compute_volumes(horizon_sec=900.0)
                self._snapshot.volumes_1h = self._compute_volumes(horizon_sec=3600.0)

                # After updating OI history, recompute approximate OI changes
                self._snapshot.oi_change_1h = self._compute_oi_change(horizon_sec=3600.0)
                self._snapshot.oi_change_4h = self._compute_oi_change(horizon_sec=14400.0)

        except Exception as e:
            logger.debug(f"Error updating asset contexts: {e}")

    def _compute_oi_change(self, horizon_sec: float) -> Dict[str, float]:
        """Approximate OI change over a lookback horizon (fractional).

        Returns percentage change: (oi_now - oi_past) / oi_past when oi_past > 0.
        """
        now = self._snapshot.timestamp
        result: Dict[str, float] = {}

        for symbol, history in self._oi_history.items():
            if not history:
                continue

            target_ts = now - horizon_sec
            past_oi = None
            # Walk backwards to find the first point at or before target_ts,
            # defaulting to the oldest available if horizon is short.
            for ts, oi_val in reversed(history):
                if ts <= target_ts:
                    past_oi = oi_val
                    break
                past_oi = oi_val

            current_oi = self._snapshot.open_interest.get(symbol)
            if past_oi is None or current_oi is None or past_oi <= 0:
                continue

            result[symbol] = (current_oi - past_oi) / past_oi

        return result

    # ------------------------------------------------------------------
    # Helpers for testing & internal reuse

    def _normalize_symbol(self, symbol: Union[str, Symbol]) -> str:
        """Normalize symbol identifier.

        For the internal Symbol enum we keep using the canonical uppercase
        value (e.g. BTC, ETH). For arbitrary string symbols (including
        synthetic equities like ``xyz:TSLA`` on Hyperliquid), we preserve the
        exact casing provided by the caller / exchange so that keys match the
        REST/WS payloads one-to-one.
        """
        if isinstance(symbol, Symbol):
            return symbol.value.upper()
        return str(symbol)

    def _update_price(self, symbol: Union[str, Symbol], price: float) -> None:
        """Update a single symbol price (testing hook)."""
        normalized = self._normalize_symbol(symbol)
        try:
            price_val = float(price)
        except (TypeError, ValueError):
            logger.warning(f"Invalid price for {normalized}: {price}")
            return

        self._snapshot.prices[normalized] = price_val
        self._snapshot.timestamp = time.time()

    def _parse_ws_message(self, message: Dict) -> None:
        """Parse a WebSocket message dict and update local snapshot (testing hook)."""
        updates = self._extract_ws_updates(message)
        if updates:
            self._apply_price_updates(updates)
        changes = self._extract_ws_changes(message)
        if changes:
            self._apply_change_updates(changes)

    # ------------------------------------------------------------------
    # Internal parsing helpers

    def _extract_ws_updates(self, data: Dict) -> Dict[str, float]:
        """Extract price updates from WS payload."""
        if data.get("channel") != "allMids":
            return {}

        mids = data.get("data", {}).get("mids", {})
        return self._extract_price_dict(mids)

    def _extract_ws_changes(self, data: Dict) -> Dict[str, Dict[str, float]]:
        """Extract optional 24h changes/volumes from WS payload."""
        if data.get("channel") != "allMids":
            return {}

        payload = data.get("data", {})
        result: Dict[str, Dict[str, float]] = {}

        if "change24h" in payload:
            result.setdefault("changes", {})
            result["changes"].update(self._extract_numeric_dict(payload["change24h"]))

        if "volume24h" in payload:
            result.setdefault("volumes", {})
            result["volumes"].update(self._extract_numeric_dict(payload["volume24h"]))

        return result

    def _extract_price_dict(self, raw: Optional[Dict]) -> Dict[str, float]:
        """Extract price dictionary from REST/WS nested payloads."""
        if not isinstance(raw, dict):
            return {}
        updates: Dict[str, float] = {}
        for symbol in self.symbols:
            value = raw.get(symbol)
            price_candidate = None

            if isinstance(value, dict):
                for key in ("mid", "mark", "price"):
                    if key in value:
                        price_candidate = value[key]
                        break
            elif value is not None:
                price_candidate = value

            if price_candidate is None:
                continue

            try:
                updates[symbol] = float(price_candidate)
            except (TypeError, ValueError):
                logger.debug(f"Ignoring non-numeric price for {symbol}: {price_candidate}")

        return updates

    def _extract_numeric_dict(self, raw: Optional[Dict]) -> Dict[str, float]:
        """Safely cast numeric dict values to float."""
        if not isinstance(raw, dict):
            return {}
        result: Dict[str, float] = {}
        for symbol, value in raw.items():
            normalized = self._normalize_symbol(symbol)
            try:
                result[normalized] = float(value)
            except (TypeError, ValueError):
                continue
        return result

    def _apply_price_updates(self, updates: Dict[str, float]) -> None:
        """Apply price updates and refresh short-term return estimates."""
        now = time.time()
        for symbol, price in updates.items():
            self._snapshot.prices[symbol] = price
            # Update local history for this symbol
            history = self._price_history.setdefault(symbol, [])
            history.append((now, price))
            # Keep up to 1 hour of history to bound memory usage
            cutoff = now - 3600.0
            while history and history[0][0] < cutoff:
                history.pop(0)

        if updates:
            self._snapshot.timestamp = now
            # Recompute short-term returns based on history
            self._snapshot.returns_5m = self._compute_returns(horizon_sec=300.0)
            self._snapshot.returns_15m = self._compute_returns(horizon_sec=900.0)
            # Use a 1h lookback for the primary % change feature
            self._snapshot.changes_24h = self._compute_returns(horizon_sec=3600.0)

    def _compute_returns(self, horizon_sec: float) -> Dict[str, float]:
        """Compute simple returns over a given lookback horizon."""
        now = self._snapshot.timestamp
        result: Dict[str, float] = {}
        for symbol, history in self._price_history.items():
            if not history:
                continue
            # Find the oldest price that is still within the horizon
            target_ts = now - horizon_sec
            past_price = None
            for ts, price in reversed(history):
                if ts <= target_ts:
                    past_price = price
                    break
                past_price = price

            current_price = self._snapshot.prices.get(symbol)
            if past_price and current_price and past_price > 0:
                result[symbol] = (current_price - past_price) / past_price
        return result

    def _apply_change_updates(self, changes: Dict[str, Dict[str, float]]) -> None:
        """Apply 24h change/volume updates and update short-term volume estimates."""
        now = time.time()
        self._snapshot.timestamp = now

        if "changes" in changes:
            for symbol, value in changes["changes"].items():
                self._snapshot.changes_24h[symbol] = value

        if "volumes" in changes:
            for symbol, value in changes["volumes"].items():
                self._snapshot.volumes_24h[symbol] = value
                history = self._volume_history.setdefault(symbol, [])
                history.append((now, value))
                # Keep up to 1 hour of history
                cutoff = now - 3600.0
                while history and history[0][0] < cutoff:
                    history.pop(0)

            # Recompute approximate short-term volumes when we have new 24h volume data
            self._snapshot.volumes_5m = self._compute_volumes(horizon_sec=300.0)
            self._snapshot.volumes_15m = self._compute_volumes(horizon_sec=900.0)
            self._snapshot.volumes_1h = self._compute_volumes(horizon_sec=3600.0)

    def _compute_volumes(self, horizon_sec: float) -> Dict[str, float]:
        """Approximate traded volume over a horizon using rolling 24h volume.

        We use positive increments of the 24h volume series over the lookback
        window as a proxy for actual traded notional in that period.
        """
        now = self._snapshot.timestamp
        result: Dict[str, float] = {}

        for symbol, history in self._volume_history.items():
            if len(history) < 2:
                continue

            cutoff = now - horizon_sec
            vol = 0.0
            _, prev_v = history[0]

            for ts, v in history[1:]:
                if ts < cutoff:
                    prev_v = v
                    continue
                delta = v - prev_v
                if delta > 0:
                    vol += delta
                prev_v = v

            if vol > 0:
                result[symbol] = vol

        return result

    async def _fetch_rest(self) -> None:
        """Fetch market data via REST API"""
        try:
            async with httpx.AsyncClient() as client:
                # Fetch all mids (mark prices)
                response = await client.post(
                    self.rest_url,
                    json={"type": "allMids"},
                    timeout=10.0,
                )
                response.raise_for_status()
                data = response.json()
                if asyncio.iscoroutine(data):  # Compatibility with AsyncMock
                    data = await data

                updates = self._extract_price_dict(data)
                if updates:
                    async with self._lock:
                        self._apply_price_updates(updates)

                logger.debug(f"Fetched REST prices: {self._snapshot.prices}")

        except Exception as e:
            logger.error(f"REST fetch error: {e}")
