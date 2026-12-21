# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Tests for risk controller"""

import pytest
from src.risk_controller import RiskController, ValidationResult
from src.models import Decision, Account, Position, Side


class TestRiskController:
    """Test cases for RiskController"""

    @pytest.fixture
    def controller(self):
        """Create a risk controller with default settings"""
        return RiskController(
            max_margin_utilization=0.5,
            max_positions_per_agent=6,
            no_pyramiding=True,
            cash_buffer_ratio=0.3,
            allow_adjust=False,
        )

    @pytest.fixture
    def account(self):
        """Create a test account"""
        return Account(
            equity=10000.0,
            free_margin=10000.0,
            positions={},
        )

    @pytest.fixture
    def decision(self):
        """Create a test decision"""
        return Decision(
            side=Side.LONG,
            coin="BTC",
            leverage=15,
            notional=3000.0,
            tp=36000.0,
            sl=32000.0,
        )

    def test_validate_accept(self, controller, account, decision):
        """Test validation accepts valid decision"""
        result, reason, adjusted = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.ACCEPT
        assert reason is None
        assert adjusted is None

    def test_validate_leverage_too_low(self, controller, account):
        """Test validation rejects leverage too low"""
        decision = Decision(
            side=Side.LONG,
            coin="BTC",
            leverage=5,
            notional=3000.0,
            tp=36000.0,
            sl=32000.0,
        )

        result, reason, _ = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.REJECT
        assert "out of range" in reason

    def test_validate_leverage_too_high(self, controller, account):
        """Test validation rejects leverage too high"""
        decision = Decision(
            side=Side.LONG,
            coin="BTC",
            leverage=25,
            notional=3000.0,
            tp=36000.0,
            sl=32000.0,
        )

        result, reason, _ = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.REJECT
        assert "out of range" in reason

    def test_validate_long_sl_above_price(self, controller, account, decision):
        """Test validation rejects LONG with SL above mark price"""
        result, reason, _ = controller.validate(decision, account, 31000.0)

        assert result == ValidationResult.REJECT
        assert "SL" in reason and "must be <" in reason

    def test_validate_long_tp_below_price(self, controller, account, decision):
        """Test validation rejects LONG with TP below mark price"""
        result, reason, _ = controller.validate(decision, account, 37000.0)

        assert result == ValidationResult.REJECT
        assert "TP" in reason and "must be >" in reason

    def test_validate_short_tp_above_price(self, controller, account):
        """Test validation rejects SHORT with TP above mark price"""
        decision = Decision(
            side=Side.SHORT,
            coin="BTC",
            leverage=15,
            notional=3000.0,
            tp=36000.0,
            sl=32000.0,
        )

        result, reason, _ = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.REJECT
        assert "TP" in reason and "must be <" in reason

    def test_validate_short_sl_below_price(self, controller, account):
        """Test validation rejects SHORT with SL below mark price"""
        decision = Decision(
            side=Side.SHORT,
            coin="BTC",
            leverage=15,
            notional=3000.0,
            tp=30000.0,
            sl=28000.0,
        )

        result, reason, _ = controller.validate(decision, account, 32000.0)

        assert result == ValidationResult.REJECT
        assert "SL" in reason and "must be >" in reason

    def test_validate_insufficient_margin(self, controller, account, decision):
        """Test validation rejects when insufficient margin"""
        account.free_margin = 100.0  # Not enough

        result, reason, _ = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.REJECT
        assert "Insufficient free margin" in reason

    def test_validate_exceeds_max_margin_utilization(self, controller, account):
        """Test validation rejects when exceeds max margin utilization"""
        # Notional of 10000 with leverage 15 = 666.67 margin
        # Max allowed = 10000 * 0.5 = 5000, so this should pass
        # But notional of 15000 with leverage 10 = 1500 margin
        # This is still < 5000, so let's use a bigger notional
        decision = Decision(
            side=Side.LONG,
            coin="BTC",
            leverage=10,
            notional=60000.0,  # Requires 6000 margin, exceeds 5000 max
            tp=36000.0,
            sl=32000.0,
        )

        result, reason, _ = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.REJECT
        assert "exceeds max allowed" in reason

    def test_validate_cash_buffer_violation(self, controller, account, decision):
        """Test validation rejects when cash buffer violated"""
        # Set free margin such that after trade, buffer is violated
        # Required margin = 3000 / 15 = 200
        # After trade: free_margin = 300 - 200 = 100
        # Buffer check: 100 / 10000 = 0.01 < 0.3 (violated)
        account.free_margin = 300.0

        result, reason, _ = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.REJECT
        assert "Cash buffer violation" in reason

    def test_validate_no_pyramiding(self, controller, account, decision):
        """Test validation rejects pyramiding"""
        # Add existing position in BTC
        account.add_position(
            Position(
                symbol="BTC",
                side=Side.LONG,
                size=0.1,
                entry=33000.0,
                tp=36000.0,
                sl=32000.0,
            )
        )

        result, reason, _ = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.REJECT
        assert "Pyramiding prohibited" in reason

    def test_validate_max_positions(self, controller, account, decision):
        """Test validation rejects when max positions reached"""
        # Add 6 positions
        for symbol in ["ETH", "SOL", "XRP", "DOGE", "BNB", "MATIC"]:
            account.add_position(
                Position(
                    symbol=symbol,
                    side=Side.LONG,
                    size=0.1,
                    entry=100.0,
                    tp=110.0,
                    sl=90.0,
                )
            )

        result, reason, _ = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.REJECT
        assert "Max positions limit reached" in reason

    def test_validate_with_adjust(self):
        """Test validation adjusts notional when allow_adjust=True"""
        controller = RiskController(
            max_margin_utilization=0.5,
            allow_adjust=True,
        )

        account = Account(equity=10000.0, free_margin=10000.0)

        # Request too much notional
        decision = Decision(
            side=Side.LONG,
            coin="BTC",
            leverage=10,
            notional=60000.0,  # Requires 6000 margin, max is 5000
            tp=36000.0,
            sl=32000.0,
        )

        result, reason, adjusted = controller.validate(decision, account, 34000.0)

        assert result == ValidationResult.ADJUST
        assert adjusted is not None
        assert adjusted.notional == 50000.0  # 5000 * 10
