# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Tests for logging utilities"""

import pytest
import tempfile
import json
from pathlib import Path
from src.logging_utils import MetricsCollector


@pytest.fixture
def temp_log_dir():
    """Create temporary log directory"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def metrics_collector(temp_log_dir):
    """Create MetricsCollector instance"""
    return MetricsCollector(log_dir=temp_log_dir)


def test_init_agent(metrics_collector):
    """Test initializing agent metrics"""
    metrics_collector.init_agent("test_agent", 10000.0)

    assert "test_agent" in metrics_collector.metrics
    m = metrics_collector.metrics["test_agent"]
    assert m["start_equity"] == 10000.0
    assert m["current_equity"] == 10000.0
    assert m["peak_equity"] == 10000.0
    assert len(m["equity_history"]) == 1
    assert m["total_fees"] == 0.0
    assert m["wins"] == 0
    assert m["losses"] == 0


def test_update_equity(metrics_collector):
    """Test updating equity"""
    metrics_collector.init_agent("test_agent", 10000.0)
    metrics_collector.update_equity("test_agent", 11000.0)

    m = metrics_collector.metrics["test_agent"]
    assert m["current_equity"] == 11000.0
    assert m["peak_equity"] == 11000.0
    assert len(m["equity_history"]) == 2


def test_update_equity_tracks_peak(metrics_collector):
    """Test that peak equity is tracked correctly"""
    metrics_collector.init_agent("test_agent", 10000.0)

    # Go up
    metrics_collector.update_equity("test_agent", 12000.0)
    assert metrics_collector.metrics["test_agent"]["peak_equity"] == 12000.0

    # Go down
    metrics_collector.update_equity("test_agent", 11000.0)
    assert metrics_collector.metrics["test_agent"]["peak_equity"] == 12000.0  # Still 12000

    # Go up again
    metrics_collector.update_equity("test_agent", 13000.0)
    assert metrics_collector.metrics["test_agent"]["peak_equity"] == 13000.0


def test_record_winning_trade(metrics_collector):
    """Test recording a winning trade"""
    metrics_collector.init_agent("test_agent", 10000.0)
    metrics_collector.record_trade(
        agent_name="test_agent",
        symbol="BTC",
        pnl=500.0,
        fee=10.0,
        hold_time=3600.0,
    )

    m = metrics_collector.metrics["test_agent"]
    assert m["wins"] == 1
    assert m["losses"] == 0
    assert m["total_fees"] == 10.0
    assert len(m["trades"]) == 1
    assert m["trades"][0]["pnl"] == 500.0


def test_record_losing_trade(metrics_collector):
    """Test recording a losing trade"""
    metrics_collector.init_agent("test_agent", 10000.0)
    metrics_collector.record_trade(
        agent_name="test_agent",
        symbol="ETH",
        pnl=-200.0,
        fee=5.0,
        hold_time=1800.0,
    )

    m = metrics_collector.metrics["test_agent"]
    assert m["wins"] == 0
    assert m["losses"] == 1
    assert m["total_fees"] == 5.0


def test_record_multiple_trades(metrics_collector):
    """Test recording multiple trades"""
    metrics_collector.init_agent("test_agent", 10000.0)

    # Win
    metrics_collector.record_trade("test_agent", "BTC", 300.0, 5.0, 3600.0)
    # Loss
    metrics_collector.record_trade("test_agent", "ETH", -100.0, 3.0, 1800.0)
    # Win
    metrics_collector.record_trade("test_agent", "SOL", 200.0, 4.0, 2400.0)

    m = metrics_collector.metrics["test_agent"]
    assert m["wins"] == 2
    assert m["losses"] == 1
    assert m["total_fees"] == 12.0
    assert len(m["trades"]) == 3


def test_get_metrics_basic(metrics_collector):
    """Test getting basic metrics"""
    metrics_collector.init_agent("test_agent", 10000.0)

    metrics = metrics_collector.get_metrics("test_agent")

    assert metrics["agent"] == "test_agent"
    assert metrics["start_equity"] == 10000.0
    assert metrics["current_equity"] == 10000.0
    assert metrics["total_return_pct"] == 0.0
    assert metrics["max_drawdown_pct"] == 0.0
    assert metrics["total_trades"] == 0
    assert metrics["win_rate_pct"] == 0.0


def test_get_metrics_with_profit(metrics_collector):
    """Test metrics calculation with profit"""
    metrics_collector.init_agent("test_agent", 10000.0)
    metrics_collector.update_equity("test_agent", 12000.0)

    metrics = metrics_collector.get_metrics("test_agent")

    assert metrics["current_equity"] == 12000.0
    assert metrics["total_return_pct"] == 20.0  # (12000-10000)/10000 * 100


def test_get_metrics_with_drawdown(metrics_collector):
    """Test metrics calculation with drawdown"""
    metrics_collector.init_agent("test_agent", 10000.0)
    metrics_collector.update_equity("test_agent", 12000.0)  # Peak
    metrics_collector.update_equity("test_agent", 10800.0)  # Drawdown

    metrics = metrics_collector.get_metrics("test_agent")

    # Max DD = (12000 - 10800) / 12000 * 100 = 10%
    assert metrics["max_drawdown_pct"] == 10.0


def test_get_metrics_win_rate(metrics_collector):
    """Test win rate calculation"""
    metrics_collector.init_agent("test_agent", 10000.0)

    # 3 wins, 2 losses = 60% win rate
    metrics_collector.record_trade("test_agent", "BTC", 100.0, 5.0, 3600.0)
    metrics_collector.record_trade("test_agent", "ETH", -50.0, 3.0, 1800.0)
    metrics_collector.record_trade("test_agent", "SOL", 200.0, 4.0, 2400.0)
    metrics_collector.record_trade("test_agent", "XRP", -30.0, 2.0, 1200.0)
    metrics_collector.record_trade("test_agent", "DOGE", 150.0, 6.0, 4800.0)

    metrics = metrics_collector.get_metrics("test_agent")

    assert metrics["total_trades"] == 5
    assert metrics["win_rate_pct"] == 60.0


def test_get_metrics_avg_hold_time(metrics_collector):
    """Test average hold time calculation"""
    metrics_collector.init_agent("test_agent", 10000.0)

    # Hold times: 3600, 1800, 2400 -> avg = 2600
    metrics_collector.record_trade("test_agent", "BTC", 100.0, 5.0, 3600.0)
    metrics_collector.record_trade("test_agent", "ETH", -50.0, 3.0, 1800.0)
    metrics_collector.record_trade("test_agent", "SOL", 200.0, 4.0, 2400.0)

    metrics = metrics_collector.get_metrics("test_agent")

    assert metrics["avg_hold_time_sec"] == 2600.0


def test_get_equity_history(metrics_collector):
    """Test getting equity history"""
    metrics_collector.init_agent("test_agent", 10000.0)
    metrics_collector.update_equity("test_agent", 11000.0)
    metrics_collector.update_equity("test_agent", 12000.0)

    history = metrics_collector.get_equity_history("test_agent")

    assert len(history) == 3
    assert history[0][1] == 10000.0
    assert history[1][1] == 11000.0
    assert history[2][1] == 12000.0


def test_save_metrics(metrics_collector, temp_log_dir):
    """Test saving metrics to file"""
    metrics_collector.init_agent("agent1", 10000.0)
    metrics_collector.update_equity("agent1", 11000.0)
    metrics_collector.record_trade("agent1", "BTC", 500.0, 10.0, 3600.0)

    metrics_collector.save_metrics()

    # Check metrics.json
    metrics_file = Path(temp_log_dir) / "metrics.json"
    assert metrics_file.exists()

    with open(metrics_file) as f:
        data = json.load(f)

    assert "agent1" in data
    assert data["agent1"]["current_equity"] == 11000.0

    # Check equity_history.json
    history_file = Path(temp_log_dir) / "equity_history.json"
    assert history_file.exists()

    with open(history_file) as f:
        history = json.load(f)

    assert "agent1" in history
    assert len(history["agent1"]) == 2


def test_save_metrics_multiple_agents(metrics_collector, temp_log_dir):
    """Test saving metrics for multiple agents"""
    metrics_collector.init_agent("agent1", 10000.0)
    metrics_collector.init_agent("agent2", 10000.0)

    metrics_collector.update_equity("agent1", 11000.0)
    metrics_collector.update_equity("agent2", 9500.0)

    metrics_collector.save_metrics()

    metrics_file = Path(temp_log_dir) / "metrics.json"
    with open(metrics_file) as f:
        data = json.load(f)

    assert "agent1" in data
    assert "agent2" in data
    assert data["agent1"]["current_equity"] == 11000.0
    assert data["agent2"]["current_equity"] == 9500.0


def test_get_metrics_nonexistent_agent(metrics_collector):
    """Test getting metrics for non-existent agent"""
    metrics = metrics_collector.get_metrics("nonexistent")
    assert metrics == {}


def test_update_equity_nonexistent_agent(metrics_collector):
    """Test updating equity for non-existent agent doesn't crash"""
    metrics_collector.update_equity("nonexistent", 12000.0)
    # Should not raise


def test_record_trade_nonexistent_agent(metrics_collector):
    """Test recording trade for non-existent agent doesn't crash"""
    metrics_collector.record_trade("nonexistent", "BTC", 100.0, 5.0, 3600.0)
    # Should not raise
