# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Tests for output parser"""

import pytest
from src.output_parser import OutputParser, ParseError
from src.models import Side


class TestOutputParser:
    """Test cases for OutputParser"""

    def test_parse_valid_long(self):
        """Test parsing a valid LONG decision"""
        text = "LONG | BTC | 15x | $2000 | TP 36000; SL 32000 | +$120"
        decision = OutputParser.parse_decision(text)

        assert decision.side == Side.LONG
        assert decision.coin == "BTC"
        assert decision.leverage == 15
        assert decision.notional == 2000.0
        assert decision.tp == 36000.0
        assert decision.sl == 32000.0
        assert decision.raw_upl == "+$120"

    def test_parse_valid_short(self):
        """Test parsing a valid SHORT decision"""
        text = "SHORT | ETH | 20 | 1500 | TP 1800; SL 2200 | -$50"
        decision = OutputParser.parse_decision(text)

        assert decision.side == Side.SHORT
        assert decision.coin == "ETH"
        assert decision.leverage == 20
        assert decision.notional == 1500.0
        assert decision.tp == 1800.0
        assert decision.sl == 2200.0

    def test_parse_with_dollar_signs(self):
        """Test parsing with $ signs"""
        text = "LONG | SOL | 12× | $3000 | TP $150; SL $120 | +$200"
        decision = OutputParser.parse_decision(text)

        assert decision.coin == "SOL"
        assert decision.leverage == 12
        assert decision.notional == 3000.0
        assert decision.tp == 150.0
        assert decision.sl == 120.0

    def test_parse_with_commas(self):
        """Test parsing with comma separators"""
        text = "LONG | BTC | 15 | $10,000 | TP 45,000; SL 38,000 | +$500"
        decision = OutputParser.parse_decision(text)

        assert decision.notional == 10000.0
        assert decision.tp == 45000.0
        assert decision.sl == 38000.0

    def test_parse_lowercase(self):
        """Test parsing with lowercase"""
        text = "long | btc | 15x | $2000 | tp 36000; sl 32000 | +$120"
        decision = OutputParser.parse_decision(text)

        assert decision.side == Side.LONG
        assert decision.coin == "BTC"

    def test_parse_alternative_keywords(self):
        """Test parsing with alternative TP/SL keywords"""
        text = "LONG | BTC | 15 | $2000 | Take Profit 36000; Stop Loss 32000 | +$120"
        decision = OutputParser.parse_decision(text)

        assert decision.tp == 36000.0
        assert decision.sl == 32000.0

    def test_parse_missing_tp(self):
        """Test parsing fails when TP is missing"""
        text = "LONG | BTC | 15 | $2000 | SL 32000 | +$120"

        with pytest.raises(ParseError, match="TP not found"):
            OutputParser.parse_decision(text)

    def test_parse_missing_sl(self):
        """Test parsing fails when SL is missing"""
        text = "LONG | BTC | 15 | $2000 | TP 36000 | +$120"

        with pytest.raises(ParseError, match="SL not found"):
            OutputParser.parse_decision(text)

    def test_parse_invalid_leverage(self):
        """Test parsing fails with invalid leverage"""
        text = "LONG | BTC | 5x | $2000 | TP 36000; SL 32000 | +$120"

        with pytest.raises(ParseError, match="out of range"):
            OutputParser.parse_decision(text)

    def test_parse_invalid_coin(self):
        """Test parsing fails with invalid coin"""
        text = "LONG | INVALID | 15x | $2000 | TP 36000; SL 32000 | +$120"

        with pytest.raises(ParseError, match="Invalid coin"):
            OutputParser.parse_decision(text)

    def test_parse_insufficient_fields(self):
        """Test parsing fails with insufficient fields"""
        text = "LONG | BTC | 15x"

        with pytest.raises(ParseError, match="Expected at least 5 fields"):
            OutputParser.parse_decision(text)

    def test_parse_multiline_extracts_first(self):
        """Test parsing extracts first valid line from multiline text"""
        text = """
        Here is my decision:
        LONG | BTC | 15x | $2000 | TP 36000; SL 32000 | +$120
        This is a good trade.
        """
        decision = OutputParser.parse_decision(text)

        assert decision.side == Side.LONG
        assert decision.coin == "BTC"

    def test_is_hold_decision(self):
        """Test HOLD detection"""
        text = "HOLD | BTC | 15x | $2000 | TP 36000; SL 32000 | +$120"

        assert OutputParser.is_hold_decision(text) is True

    def test_is_not_hold_decision(self):
        """Test non-HOLD detection"""
        text = "LONG | BTC | 15x | $2000 | TP 36000; SL 32000 | +$120"

        assert OutputParser.is_hold_decision(text) is False
