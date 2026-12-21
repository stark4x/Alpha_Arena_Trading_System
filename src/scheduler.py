# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Main scheduler for the trading system."""

import asyncio
import time
import logging
import os
import json
from pathlib import Path
from typing import Dict, List, Optional

from src.models import AgentConfig, Decision, Side
from src.catalog import agent_key
from src.market_data import MarketData
from src.account_state import AccountState
from src.prompt_composer import PromptComposer
from src.model_manager import ModelManager
from src.monk_output_parser import MonkJSONParser
from src.output_parser import OutputParser, ParseError
from src.risk_controller import RiskController, ValidationResult
from src.executor_hl import HLExecutor
from src.logging_utils import TradingLogger, MetricsCollector
from src.order_updates import OrderUpdates

logger = logging.getLogger(__name__)


class Scheduler:
    """
    Main scheduler that orchestrates the trading system.

    Runs a heartbeat loop that:
    1. Updates market data and account states
    2. Composes prompts for each agent
    3. Queries each enabled model on the market snapshot
    4. Parses and validates decisions
    5. Executes approved trades
    6. Updates metrics and logs
    """

    def __init__(
        self,
        config: dict,
        agents: List[AgentConfig],
        market_data: MarketData,
        model_manager: ModelManager,
        risk_controller: RiskController,
        trading_logger: TradingLogger,
        metrics_collector: MetricsCollector,
    ):
        """
        Initialize scheduler.

        Args:
            config: System configuration
            agents: List of agent configurations
            market_data: Market data manager
            model_manager: LLM model manager
            risk_controller: Risk controller
            trading_logger: Trading logger
            metrics_collector: Metrics collector
        """
        self.config = config
        self.agents = agents
        self.market_data = market_data
        self.model_manager = model_manager
        self.risk_controller = risk_controller
        self.trading_logger = trading_logger
        self.metrics_collector = metrics_collector

        # Tick interval
        self.tick_interval = config.get("scheduler", {}).get("tick_interval_sec", 120)
        # Per-model call timeout (seconds)
        self.model_timeout = config.get("scheduler", {}).get("model_timeout_sec", 60.0)

        # Output mode: 'legacy_line' (default) or 'monk_json'
        self.output_mode = config.get("output_mode", "legacy_line")
        self.monk_mode = self.output_mode == "monk_json"

        # Account states and executors per agent
        self.account_states: Dict[str, AccountState] = {}
        self.executors: Dict[str, HLExecutor] = {}

        # Prompt composer
        symbol_list = config.get("symbols", [])
        leverage_cfg = config.get("leverage", {})
        leverage_range = (
            leverage_cfg.get("min", 10),
            leverage_cfg.get("max", 20),
        )
        prompt_cfg = config.get("prompt") or config.get("prompts") or {}
        system_prompt_override = (
            prompt_cfg.get("system") if isinstance(prompt_cfg, dict) else None
        ) or config.get("system_prompt")

        self.prompt_composer = PromptComposer(
            symbols=symbol_list,
            leverage_range=leverage_range,
            system_prompt=system_prompt_override,
            output_mode=self.output_mode,
        )

        # Output parsers
        self.output_parser = OutputParser()
        self.monk_parser = MonkJSONParser() if self.monk_mode else None

        # Running flag
        self._running = False

        # Paused agents (runtime)
        self.paused_agents: set[str] = set()
        self._env_paused: set[str] = set()
        self._file_paused: set[str] = set()
        self._manual_paused: set[str] = set()

        # Files for control/status
        log_dir = Path(self.config.get("logging", {}).get("dir", "./logs"))
        log_dir.mkdir(parents=True, exist_ok=True)
        self.control_file = log_dir / "control.json"
        self.agents_status_file = log_dir / "agents.json"

        # Kill switch (max drawdown fuse)
        risk_cfg = config.get("risk", {})
        self.kill_switch_drawdown = risk_cfg.get("kill_switch_drawdown")  # fraction, e.g. 0.8
        self.kill_switch_scope = risk_cfg.get("kill_switch_scope", "agent")  # 'agent'|'global'
        self._fused_agents: set[str] = set()
        self._global_fused: bool = False

        # Order updates listener (initialized in setup_agents)
        self.order_updates: Optional[OrderUpdates] = None

    def _refresh_pauses(self) -> None:
        """A dashboard resume may only remove a pause requested by the dashboard."""
        names = {a.name for a in self.agents}
        self._env_paused = {
            agent_key(value.strip(), names)
            for value in os.getenv("PAUSED_AGENTS", "").split(",") if value.strip()
        }
        try:
            data = json.loads(self.control_file.read_text(encoding="utf-8"))
            paused = data.get("paused_agents", []) if isinstance(data, dict) else None
            if not isinstance(paused, list) or not all(isinstance(x, str) for x in paused):
                raise ValueError("Invalid pause list")
            self._file_paused = {agent_key(name, names) for name in paused}
        except FileNotFoundError:
            self._file_paused = set()
        except (ValueError, OSError):
            logger.warning("Unreadable control file. Pausing agents until repaired.")
            self._file_paused = names
        self.paused_agents = names if self._global_fused else (
            self._file_paused | self._env_paused | self._manual_paused | self._fused_agents
        )

    def _write_agents_status(self) -> None:
        """Write agents status (wallet/account/paused/enabled) to logs/agents.json."""
        try:
            payload = {}
            for a in self.agents:
                execu = self.executors.get(a.name)
                wallet_addr = getattr(execu, "wallet_address", None)
                # Prefer configured account address, then env var, then wallet itself.
                account_addr = (
                    a.account_address
                    or os.getenv(getattr(a, "account_address_env", "") or "")
                    or wallet_addr
                )
                client = self.model_manager.clients.get(a.name)
                payload[a.name] = {
                    "model": a.model,
                    "last_model": getattr(client, "last_model", None),
                    "network": self.config.get("mode"),
                    "pause_locked": self._global_fused or a.name in (
                        self._fused_agents | self._env_paused | self._manual_paused
                    ),
                    "wallet_address": wallet_addr,
                    "account_address": account_addr,
                    "enabled": getattr(a, "enabled", True),
                    "paused": a.name in self.paused_agents,
                }
            self.agents_status_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False))
        except Exception:
            pass

    def pause_agent(self, name: str) -> None:
        self._manual_paused.add(name)
        self.paused_agents.add(name)

    def resume_agent(self, name: str) -> None:
        self._manual_paused.discard(name)
        self._refresh_pauses()

    def setup_agents(self) -> None:
        """Set up account states and executors for all agents"""
        info_url = self.config["hl"]["rpc_url"]
        exchange_url = self.config["hl"]["exchange_url"]

        active_agents: List[AgentConfig] = []

        for agent in self.agents:
            if hasattr(agent, "enabled") and not agent.enabled:
                logger.info(f"Agent disabled by config: {agent.name}")
                continue
            # Get private key from environment
            import os

            private_key = os.getenv(agent.wallet_env)
            if not private_key:
                logger.error(f"Private key not found for {agent.name}: {agent.wallet_env}")
                continue

            # Resolve account address (public address used for /info & WS)
            acct_addr = agent.account_address
            if not acct_addr and getattr(agent, "account_address_env", None):
                acct_addr = os.getenv(agent.account_address_env)

            # Create executor
            executor = HLExecutor(
                exchange_url=exchange_url,
                info_url=info_url,
                private_key=private_key,
                agent_name=agent.name,
                account_address=acct_addr,
            )
            self.executors[agent.name] = executor

            # Create account state
            account_state = AccountState(
                rest_url=info_url,
                wallet_address=(acct_addr or executor.wallet_address),
                start_equity=agent.start_equity,
            )
            self.account_states[agent.name] = account_state

            # Initialize metrics
            self.metrics_collector.init_agent(agent.name, agent.start_equity)

            logger.info(f"Set up agent: {agent.name}")

            active_agents.append(agent)

        # Keep only successfully initialized agents
        self.agents = active_agents

        # Prepare order updates WS listener
        try:
            wallet_to_agent = {}
            for a in self.agents:
                acct_addr = a.account_address
                if not acct_addr and getattr(a, "account_address_env", None):
                    acct_addr = os.getenv(a.account_address_env)
                key = (acct_addr or self.executors[a.name].wallet_address).lower()
                wallet_to_agent[key] = a.name
            self.order_updates = OrderUpdates(
                wss_url=self.config["hl"]["wss_url"],
                wallet_to_agent=wallet_to_agent,
                on_wallet_event=self._on_wallet_event,
            )
        except Exception as e:
            logger.warning(f"Failed to prepare OrderUpdates: {e}")

        # Write initial agents status
        self._refresh_pauses()
        self._write_agents_status()

    async def run(self) -> None:
        """Run the main scheduler loop"""
        self._running = True
        self.trading_logger.log_info("Scheduler started")

        tick_count = 0

        try:
            # Start order updates listener if configured
            try:
                if self.order_updates:
                    await self.order_updates.start()
            except Exception as e:
                logger.warning(f"OrderUpdates start failed: {e}")

            while self._running:
                tick_start = time.time()
                tick_count += 1

                # Refresh paused agents from control file / env var（runtime control）
                self._refresh_pauses()

                self.trading_logger.log_info(f"=== Tick {tick_count} ===")

                # Run tick
                await self._run_tick()

                # Calculate sleep time
                elapsed = time.time() - tick_start
                sleep_time = max(0, self.tick_interval - elapsed)

                self.trading_logger.log_info(
                    f"Tick {tick_count} completed in {elapsed:.2f}s, sleeping {sleep_time:.2f}s"
                )

                # Save metrics
                self.metrics_collector.save_metrics()
                # Persist current agents status
                self._write_agents_status()

                # Sleep until next tick
                await asyncio.sleep(sleep_time)

        except KeyboardInterrupt:
            self.trading_logger.log_info("Scheduler interrupted by user")
        except Exception as e:
            self.trading_logger.log_error("scheduler", f"Fatal error: {e}", e)
        finally:
            self._running = False
            self.trading_logger.log_info("Scheduler stopped")
            try:
                if self.order_updates:
                    await self.order_updates.stop()
            except Exception:
                pass

    async def _run_tick(self) -> None:
        """Run a single tick"""
        # 1. Update market data (prices via WS + asset contexts via REST)
        try:
            await self.market_data.update_asset_contexts()
        except Exception:
            # Soft-fail: keep using last known snapshot
            pass

        market_snapshot = self.market_data.snapshot()

        if not market_snapshot.prices:
            self.trading_logger.log_warning("No market data available, skipping tick")
            return

        # 2. Process each agent
        for agent in self.agents:
            await self._process_agent(agent, market_snapshot)

    async def _process_agent(self, agent: AgentConfig, market_snapshot) -> None:
        """Process a single agent for this tick"""
        agent_name = agent.name

        try:
            # Skip if paused
            if agent_name in self.paused_agents:
                self.trading_logger.log_info(f"{agent_name}: paused; skipping tick")
                return
            # 1. Refresh account state
            account_state = self.account_states.get(agent_name)
            if account_state is None:
                self.trading_logger.log_warning(
                    f"Skipping {agent_name}: no account state available"
                )
                return
            account = await account_state.refresh()

            # Update metrics
            self.metrics_collector.update_equity(agent_name, account.equity)

            # Kill switch check: pause agent or all upon excessive drawdown
            if self.kill_switch_drawdown is not None and not self._global_fused:
                m = self.metrics_collector.get_metrics(agent_name)
                peak = m.get("peak_equity", account.equity)
                cur = m.get("current_equity", account.equity)
                if peak > 0:
                    dd = (peak - cur) / peak
                    if dd >= float(self.kill_switch_drawdown):
                        if self.kill_switch_scope == "global":
                            self._global_fused = True
                            self.paused_agents = {a.name for a in self.agents}
                            self.trading_logger.log_error(
                                "risk",
                                f"Global kill-switch triggered at drawdown {dd:.2%}; pausing all agents",
                            )
                            return
                        else:
                            if agent_name not in self._fused_agents:
                                self._fused_agents.add(agent_name)
                                self.pause_agent(agent_name)
                                self.trading_logger.log_error(
                                    agent_name,
                                    f"Kill-switch triggered at drawdown {dd:.2%}; agent paused",
                                )
                                return

            # 2. Compose prompt
            prompt = self.prompt_composer.compose_full_prompt(
                account=account,
                market=market_snapshot,
                cumulative_fees=account.cumulative_fees,
            )

            self.trading_logger.log_prompt(agent_name, prompt)

            # 3. Query model
            response = await self.model_manager.query(
                agent_name,
                prompt,
                timeout=float(self.model_timeout),
            )

            if not response:
                self.trading_logger.log_error(agent_name, "No response from model")
                return

            # 4. Parse and act on model output
            if self.monk_mode and self.monk_parser is not None:
                await self._handle_monk_output(
                    agent_name=agent_name,
                    account_state=account_state,
                    account=account,
                    market_snapshot=market_snapshot,
                    raw_output=response,
                )
            else:
                await self._handle_legacy_output(
                    agent_name=agent_name,
                    account_state=account_state,
                    account=account,
                    market_snapshot=market_snapshot,
                    raw_output=response,
                )

        except Exception as e:
            self.trading_logger.log_error(agent_name, f"Error processing agent: {e}", e)

    def stop(self) -> None:
        """Stop the scheduler"""
        self._running = False

    async def _on_wallet_event(self, wallet: str, agent_name: str, payload: dict) -> None:
        """Handle wallet-specific WS events; refresh account for consistency."""
        try:
            if agent_name in self.account_states:
                await self.account_states[agent_name].refresh()
                self.trading_logger.log_position_update(
                    agent_name,
                    payload.get("coin", "*"),
                    "ws_update",
                    {"event": payload},
                )
        except Exception as e:
            self.trading_logger.log_error(agent_name, f"Error handling wallet event: {e}")

    async def _handle_legacy_output(
        self,
        agent_name: str,
        account_state: AccountState,
        account,
        market_snapshot,
        raw_output: str,
    ) -> None:
        """Handle legacy single-line output format."""
        try:
            decision = self.output_parser.parse_decision(raw_output)
            self.trading_logger.log_model_output(agent_name, raw_output, decision)
        except ParseError as exc:
            self.trading_logger.log_model_output(agent_name, raw_output, error=str(exc))
            self.trading_logger.log_error(agent_name, f"Parse error: {exc}")
            return

        mark_price = market_snapshot.get_price(decision.coin)
        if not mark_price:
            self.trading_logger.log_error(agent_name, f"No price for {decision.coin}")
            return

        result, reason, adjusted = self.risk_controller.validate(
            decision,
            account,
            mark_price,
        )

        if result == ValidationResult.REJECT:
            self.trading_logger.log_warning(
                f"{agent_name}: Decision rejected - {reason}",
            )
            return

        final_decision = adjusted if adjusted else decision

        if result == ValidationResult.ADJUST:
            self.trading_logger.log_info(
                f"{agent_name}: Decision adjusted - "
                f"notional {decision.notional} -> {final_decision.notional}",
            )

        executor = self.executors[agent_name]
        success, position = await executor.execute_trade_with_tpsl(
            symbol=final_decision.coin,
            side=final_decision.side,
            notional=final_decision.notional,
            leverage=final_decision.leverage,
            tp_price=final_decision.tp,
            sl_price=final_decision.sl,
            current_price=mark_price,
        )

        if success and position:
            account_state.update_position(position)
            self.trading_logger.log_trade(
                agent_name,
                {
                    "symbol": position.symbol,
                    "side": position.side.value,
                    "size": position.size,
                    "entry": position.entry,
                    "leverage": position.leverage,
                    "tp": position.tp,
                    "sl": position.sl,
                    "notional": final_decision.notional,
                    "ts": time.time(),
                },
            )
            self.trading_logger.log_info(f"{agent_name}: Trade executed successfully")
        else:
            self.trading_logger.log_error(agent_name, "Trade execution failed")

    async def _handle_monk_output(
        self,
        agent_name: str,
        account_state: AccountState,
        account,
        market_snapshot,
        raw_output: str,
    ) -> None:
        """Handle Monk Mode JSON output (multi-symbol actions)."""
        if self.monk_parser is None:
            self.trading_logger.log_error(agent_name, "Monk parser not initialized")
            return

        try:
            actions = self.monk_parser.parse_actions(raw_output)
            self.trading_logger.log_model_output(agent_name, raw_output, actions)
        except ParseError as exc:
            self.trading_logger.log_model_output(agent_name, raw_output, error=str(exc))
            self.trading_logger.log_error(agent_name, f"Parse error: {exc}")
            return

        executor = self.executors[agent_name]

        # 1) First handle non-risk-increasing actions: HOLD / CLOSE.
        for symbol, action in actions.items():
            pos = account.get_position(symbol)
            signal = action.signal

            if signal == "hold":
                if pos is None:
                    # Common and not an error: holding flat on a symbol.
                    self.trading_logger.log_debug(
                        f"{agent_name}: HOLD for {symbol} but no existing position; skipping",
                    )
                continue

            if signal == "close":
                if pos is None:
                    self.trading_logger.log_warning(
                        f"{agent_name}: CLOSE for {symbol} but no existing position; skipping",
                    )
                    continue

                # Close via reduce-only market order.
                exit_side = Side.SHORT if pos.side == Side.LONG else Side.LONG
                order_id = await executor.place_market_order(
                    symbol,
                    exit_side,
                    pos.size,
                    reduce_only=True,
                )
                if order_id:
                    account_state.remove_position(symbol)
                    self.trading_logger.log_trade(
                        agent_name,
                        {
                            "symbol": symbol,
                            "side": exit_side.value,
                            "size": pos.size,
                            "entry": pos.entry,
                            "action": "close",
                            "oid": order_id,
                            "ts": time.time(),
                        },
                    )
                    self.trading_logger.log_info(
                        f"{agent_name}: Closed position in {symbol} (oid={order_id})",
                    )
                else:
                    self.trading_logger.log_error(
                        agent_name,
                        f"Failed to close position in {symbol}",
                    )

        # 2) Handle at most one risk-increasing action (new entry / add) per tick.
        entry_actions = [
            (symbol, action)
            for symbol, action in actions.items()
            if action.signal in {"buy_to_enter", "sell_to_enter"}
        ]

        if not entry_actions:
            return

        symbol, action = entry_actions[0]
        mark_price = market_snapshot.get_price(symbol)
        if mark_price is None:
            self.trading_logger.log_error(agent_name, f"No price for {symbol}")
            return

        side = Side.LONG if action.signal == "buy_to_enter" else Side.SHORT

        # Determine whether this is a new position or an add.
        existing_pos = account.get_position(symbol)
        is_add = bool(action.is_add)

        if existing_pos is None and is_add:
            self.trading_logger.log_warning(
                f"{agent_name}: is_add=True for {symbol} but no existing position; skipping",
            )
            return

        if existing_pos is not None and not is_add:
            self.trading_logger.log_warning(
                f"{agent_name}: entry for {symbol} without is_add=True while position exists; skipping",
            )
            return

        if existing_pos is not None and is_add:
            # Only allow adding to winning positions.
            if existing_pos.unrealized_pnl <= 0:
                self.trading_logger.log_warning(
                    f"{agent_name}: cannot add to non-profitable position in {symbol}; skipping",
                )
                return

        if action.quantity is None:
            self.trading_logger.log_error(
                agent_name,
                f"Missing quantity for entry action on {symbol}",
            )
            return

        notional = action.quantity * mark_price

        if action.leverage is None:
            self.trading_logger.log_error(
                agent_name,
                f"Missing leverage for entry action on {symbol}",
            )
            return

        leverage_int = int(action.leverage)

        if action.profit_target is None or action.stop_loss is None:
            self.trading_logger.log_error(
                agent_name,
                f"Missing TP/SL for entry action on {symbol}",
            )
            return

        decision = Decision(
            side=side,
            coin=symbol,
            leverage=leverage_int,
            notional=notional,
            tp=action.profit_target,
            sl=action.stop_loss,
            risk_usd=action.risk_usd,
            confidence=action.confidence,
        )

        result, reason, adjusted = self.risk_controller.validate(
            decision,
            account,
            mark_price,
        )

        if result == ValidationResult.REJECT:
            self.trading_logger.log_warning(
                f"{agent_name}: Monk entry rejected for {symbol} - {reason}",
            )
            return

        final_decision = adjusted if adjusted else decision

        if result == ValidationResult.ADJUST:
            self.trading_logger.log_info(
                f"{agent_name}: Monk decision adjusted for {symbol} - "
                f"notional {decision.notional} -> {final_decision.notional}",
            )

        success, position = await executor.execute_trade_with_tpsl(
            symbol=final_decision.coin,
            side=final_decision.side,
            notional=final_decision.notional,
            leverage=final_decision.leverage,
            tp_price=final_decision.tp,
            sl_price=final_decision.sl,
            current_price=mark_price,
        )

        if success and position:
            account_state.update_position(position)
            self.trading_logger.log_trade(
                agent_name,
                {
                    "symbol": position.symbol,
                    "side": position.side.value,
                    "size": position.size,
                    "entry": position.entry,
                    "leverage": position.leverage,
                    "tp": position.tp,
                    "sl": position.sl,
                    "notional": final_decision.notional,
                    "ts": time.time(),
                    "monk": True,
                },
            )
            self.trading_logger.log_info(
                f"{agent_name}: Monk trade executed successfully for {symbol}",
            )
        else:
            self.trading_logger.log_error(
                agent_name,
                f"Monk trade execution failed for {symbol}",
            )
