"""Main entry point for Alpha Arena Clone trading system."""

import asyncio
import os
import sys
import yaml
import logging

from dotenv import load_dotenv

from src.models import AgentConfig
from src.market_data import MarketData
from src.model_manager import (
    ModelManager,
    OpenAIClient,
    AnthropicClient,
    DeepSeekClient,
    GeminiClient,
)
from src.risk_controller import RiskController
from src.scheduler import Scheduler
from src.logging_utils import TradingLogger, MetricsCollector

logger = logging.getLogger(__name__)


def load_config(config_path: str = "config/default.yaml") -> dict:
    """Load configuration from YAML file"""
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)
    return config


def setup_model_manager(agents: list[AgentConfig]) -> ModelManager:
    """Set up model manager with all agent clients"""
    manager = ModelManager()

    for agent in agents:
        # Get API key from environment
        api_key = os.getenv(agent.api_key_env)
        if not api_key:
            logger.warning(f"API key not found for {agent.name}: {agent.api_key_env}")
            continue

        # Create appropriate client based on model type
        model_lower = agent.model.lower()

        if "gpt" in model_lower or "openai" in model_lower:
            # Use the model id exactly as provided in config
            client = OpenAIClient(api_key, agent.model)

        elif "claude" in model_lower or "anthropic" in model_lower:
            client = AnthropicClient(api_key, agent.model)

        elif "deepseek" in model_lower:
            client = DeepSeekClient(api_key, agent.model)

        elif "gemini" in model_lower:
            client = GeminiClient(api_key, agent.model)

        else:
            logger.warning(f"Unknown model type for {agent.name}: {agent.model}")
            continue

        manager.register_client(agent.name, client)
        logger.info(f"Registered model client for {agent.name}: {agent.model}")

    return manager


async def main() -> None:
    """Main entry point"""
    # Load environment variables
    load_dotenv()

    # Load configuration
    config_path = os.getenv("CONFIG_PATH", "config/default.yaml")
    config = load_config(config_path)

    # Set up logging
    log_level = config.get("logging", {}).get("level", "INFO")
    log_dir = config.get("logging", {}).get("dir", "./logs")
    trading_logger = TradingLogger(log_dir=log_dir, level=log_level)

    trading_logger.log_info("=" * 60)
    trading_logger.log_info("Alpha Arena Clone - Starting")
    trading_logger.log_info(f"Mode: {config['mode']}")
    trading_logger.log_info("=" * 60)

    # Parse agent configurations
    agents = []
    for agent_cfg in config.get("agents", []):
        try:
            agent = AgentConfig(
                name=agent_cfg["name"],
                model=agent_cfg["model"],
                api_key_env=agent_cfg["api_key_env"],
                wallet_env=agent_cfg["wallet_env"],
                start_equity=agent_cfg["start_equity"],
                enabled=agent_cfg.get("enabled", True),
                account_address=agent_cfg.get("account_address"),
                account_address_env=agent_cfg.get("account_address_env"),
            )
            agents.append(agent)
            trading_logger.log_info(f"Loaded agent: {agent.name}")
        except Exception as e:
            trading_logger.log_error("config", f"Error loading agent config: {e}", e)

    if not agents:
        trading_logger.log_error("config", "No agents configured")
        return

    # Set up market data
    market_data = MarketData(
        wss_url=config["hl"]["wss_url"],
        rest_url=config["hl"]["rpc_url"],
        symbols=config["symbols"],
    )

    # Set up model manager
    model_manager = setup_model_manager(agents)

    # Set up risk controller
    risk_config = config.get("risk", {})
    leverage_cfg = config.get("leverage", {}) or {}
    risk_controller = RiskController(
        max_margin_utilization=risk_config.get("max_margin_utilization", 0.5),
        max_positions_per_agent=risk_config.get("max_positions_per_agent", 6),
        no_pyramiding=risk_config.get("no_pyramiding", True),
        cash_buffer_ratio=risk_config.get("cash_buffer_ratio", 0.3),
        kill_switch_drawdown=risk_config.get("kill_switch_drawdown", 0.8),
        allow_adjust=False,  # Strict mode by default
        min_leverage=leverage_cfg.get("min", 10),
        max_leverage=leverage_cfg.get("max", 20),
        min_confidence=risk_config.get("min_confidence"),
        min_rr=risk_config.get("min_rr"),
        enforce_risk_fraction=risk_config.get("enforce_risk_fraction", False),
    )

    # Set up metrics collector
    metrics_collector = MetricsCollector(log_dir=log_dir)

    # Set up scheduler
    scheduler = Scheduler(
        config=config,
        agents=agents,
        market_data=market_data,
        model_manager=model_manager,
        risk_controller=risk_controller,
        trading_logger=trading_logger,
        metrics_collector=metrics_collector,
    )

    # Set up agents (account states and executors)
    scheduler.setup_agents()

    # Start market data
    await market_data.start()

    # Wait for initial data
    trading_logger.log_info("Waiting for initial market data...")
    await asyncio.sleep(5)

    # Check if we have data
    snapshot = market_data.snapshot()
    if not snapshot.prices:
        trading_logger.log_error("market_data", "No market data received")
        await market_data.stop()
        return

    trading_logger.log_info(f"Market data ready: {snapshot.prices}")

    # Run scheduler
    try:
        await scheduler.run()
    except KeyboardInterrupt:
        trading_logger.log_info("Interrupted by user")
    finally:
        # Cleanup
        trading_logger.log_info("Shutting down...")
        scheduler.stop()
        await market_data.stop()
        trading_logger.log_info("Shutdown complete")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nShutdown requested by user")
        sys.exit(0)
