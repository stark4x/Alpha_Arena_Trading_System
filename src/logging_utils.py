# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Logging utilities for the trading system."""

import logging
import json
import time
from pathlib import Path
from typing import Any, Dict


class TradingLogger:
    """
    Manages multiple log files for different aspects of the system.

    Log files:
    - prompt.log: System prompts and observations
    - model_output.log: Raw LLM outputs and parsing results
    - trades.log: Trade executions and order events
    - positions.log: Position changes and UPL updates
    - errors.log: Errors and exceptions
    - main.log: General system logs
    """

    def __init__(self, log_dir: str = "./logs", level: str = "INFO"):
        """
        Initialize trading logger.

        Args:
            log_dir: Directory for log files
            level: Logging level (DEBUG, INFO, WARNING, ERROR)
        """
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # Set up logging level
        self.level = getattr(logging, level.upper(), logging.INFO)

        # Create loggers
        self.prompt_logger = self._create_logger("prompt", "prompt.log")
        self.model_output_logger = self._create_logger("model_output", "model_output.log")
        self.trades_logger = self._create_logger("trades", "trades.log")
        self.positions_logger = self._create_logger("positions", "positions.log")
        self.errors_logger = self._create_logger("errors", "errors.log")
        self.main_logger = self._create_logger("main", "main.log")

        # Also set up root logger
        logging.basicConfig(
            level=self.level,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        )

        # Reduce noise from third-party HTTP clients in console/logs.
        logging.getLogger("httpx").setLevel(logging.WARNING)

    def _create_logger(self, name: str, filename: str) -> logging.Logger:
        """Create a logger with file handler"""
        logger = logging.getLogger(name)
        logger.setLevel(self.level)
        logger.propagate = False

        # File handler
        file_handler = logging.FileHandler(self.log_dir / filename)
        file_handler.setLevel(self.level)

        # Formatter
        formatter = logging.Formatter(
            "%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        )
        file_handler.setFormatter(formatter)

        logger.addHandler(file_handler)

        # Also add console handler for main logger
        if name == "main":
            console_handler = logging.StreamHandler()
            console_handler.setLevel(self.level)
            console_handler.setFormatter(formatter)
            logger.addHandler(console_handler)

        return logger

    def log_prompt(self, agent_name: str, prompt: str) -> None:
        """Log a prompt sent to an agent (full, non-truncated for auditability)."""
        self.prompt_logger.info(f"[{agent_name}] {prompt}")

    def log_model_output(
        self,
        agent_name: str,
        raw_output: str,
        parsed: Any = None,
        error: str = None,
    ) -> None:
        """Log model output and parsing result"""
        msg = f"[{agent_name}] Raw: {raw_output}"
        if parsed:
            msg += f" | Parsed: {parsed}"
        if error:
            msg += f" | Error: {error}"
        self.model_output_logger.info(msg)

    def log_trade(self, agent_name: str, trade_data: Dict[str, Any]) -> None:
        """Log a trade execution"""
        self.trades_logger.info(f"[{agent_name}] {json.dumps(trade_data)}")

    def log_position_update(
        self,
        agent_name: str,
        symbol: str,
        action: str,
        details: Dict[str, Any],
    ) -> None:
        """Log a position update"""
        msg = f"[{agent_name}] {symbol} {action}: {json.dumps(details)}"
        self.positions_logger.info(msg)

    def log_error(self, agent_name: str, error: str, exception: Exception = None) -> None:
        """Log an error"""
        msg = f"[{agent_name}] {error}"
        if exception:
            msg += f" | Exception: {type(exception).__name__}: {str(exception)}"
        self.errors_logger.error(msg)

    def log_info(self, message: str) -> None:
        """Log general info"""
        self.main_logger.info(message)

    def log_warning(self, message: str) -> None:
        """Log warning"""
        self.main_logger.warning(message)

    def log_debug(self, message: str) -> None:
        """Log debug info"""
        self.main_logger.debug(message)


class MetricsCollector:
    """
    Collects and tracks performance metrics for agents.

    Metrics:
    - Equity curve
    - Return %
    - Max drawdown
    - Win rate
    - Average hold time
    - Total fees
    - Number of trades
    """

    def __init__(self, log_dir: str = "./logs"):
        """Initialize metrics collector"""
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # Metrics storage
        self.metrics: Dict[str, Dict[str, Any]] = {}

    def init_agent(self, agent_name: str, start_equity: float) -> None:
        """Initialize metrics for an agent"""
        self.metrics[agent_name] = {
            "start_equity": start_equity,
            "current_equity": start_equity,
            "peak_equity": start_equity,
            "max_drawdown_pct": 0.0,
            "equity_history": [(time.time(), start_equity)],
            "trades": [],
            "total_fees": 0.0,
            "wins": 0,
            "losses": 0,
        }

    def update_equity(self, agent_name: str, equity: float) -> None:
        """Update current equity"""
        if agent_name not in self.metrics:
            return

        m = self.metrics[agent_name]
        m["current_equity"] = equity
        m["equity_history"].append((time.time(), equity))

        # Update peak
        if equity > m["peak_equity"]:
            m["peak_equity"] = equity
        if m["peak_equity"] > 0:
            drawdown = (m["peak_equity"] - equity) / m["peak_equity"] * 100
            m["max_drawdown_pct"] = max(m["max_drawdown_pct"], drawdown)

    def record_trade(
        self,
        agent_name: str,
        symbol: str,
        pnl: float,
        fee: float,
        hold_time: float,
    ) -> None:
        """Record a completed trade"""
        if agent_name not in self.metrics:
            return

        m = self.metrics[agent_name]
        m["trades"].append(
            {
                "symbol": symbol,
                "pnl": pnl,
                "fee": fee,
                "hold_time": hold_time,
                "timestamp": time.time(),
            }
        )
        m["total_fees"] += fee

        if pnl > 0:
            m["wins"] += 1
        else:
            m["losses"] += 1

    def get_metrics(self, agent_name: str) -> Dict[str, Any]:
        """Get current metrics for an agent"""
        if agent_name not in self.metrics:
            return {}

        m = self.metrics[agent_name]

        # Calculate metrics
        total_return = (m["current_equity"] - m["start_equity"]) / m["start_equity"] * 100

        total_trades = m["wins"] + m["losses"]
        win_rate = m["wins"] / total_trades * 100 if total_trades > 0 else 0

        avg_hold = sum(t["hold_time"] for t in m["trades"]) / len(m["trades"]) if m["trades"] else 0

        return {
            "agent": agent_name,
            "start_equity": m["start_equity"],
            "current_equity": m["current_equity"],
            "total_return_pct": total_return,
            "peak_equity": m["peak_equity"],
            "max_drawdown_pct": m["max_drawdown_pct"],
            "total_trades": total_trades,
            "win_rate_pct": win_rate,
            "total_fees": m["total_fees"],
            "avg_hold_time_sec": avg_hold,
        }

    def get_equity_history(self, agent_name: str) -> list:
        """
        Get equity history for an agent.

        Returns:
            List of (timestamp, equity) tuples
        """
        if agent_name not in self.metrics:
            return []
        return self.metrics[agent_name]["equity_history"]

    def save_metrics(self) -> None:
        """Save metrics to JSON file"""
        metrics_file = self.log_dir / "metrics.json"

        all_metrics = {agent: self.get_metrics(agent) for agent in self.metrics.keys()}

        # Also save equity history
        equity_history_file = self.log_dir / "equity_history.json"
        equity_history = {
            agent: [
                {"timestamp": ts, "equity": eq} for ts, eq in self.metrics[agent]["equity_history"]
            ]
            for agent in self.metrics.keys()
        }

        with open(metrics_file, "w") as f:
            json.dump(all_metrics, f, indent=2)

        with open(equity_history_file, "w") as f:
            json.dump(equity_history, f, indent=2)
