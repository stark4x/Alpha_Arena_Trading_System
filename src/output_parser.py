# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Parser for LLM trading decision output"""

import re
from typing import Optional
from src.models import Decision, Side


class ParseError(Exception):
    """Raised when parsing fails"""

    pass


class OutputParser:
    """Parses LLM output into structured Decision objects"""

    # Expected format: SIDE | COIN | LEVERAGE | NOTIONAL | EXIT PLAN | UNREALIZED P&L

    @staticmethod
    def _extract_first_line(text: str) -> str:
        """Extract first non-empty line from text"""
        lines = text.strip().split("\n")
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            # Skip narration lines that don't contain field separators
            if "|" not in line:
                continue
            return line
        raise ParseError("No valid line found in output")

    @staticmethod
    def _normalize(s: str) -> str:
        """Normalize string: strip, uppercase"""
        return s.strip().upper()

    @staticmethod
    def _extract_side(s: str) -> Side:
        """Extract and validate trading side"""
        s = OutputParser._normalize(s)
        if "LONG" in s:
            return Side.LONG
        elif "SHORT" in s:
            return Side.SHORT
        else:
            raise ParseError(f"Invalid side: {s}")

    @staticmethod
    def _extract_coin(s: str) -> str:
        """Extract and validate coin symbol"""
        s = OutputParser._normalize(s)
        valid_coins = {"BTC", "ETH", "SOL", "XRP", "DOGE", "BNB"}
        for coin in valid_coins:
            if coin in s:
                return coin
        raise ParseError(f"Invalid coin: {s}")

    @staticmethod
    def _extract_leverage(s: str) -> int:
        """Extract leverage as integer"""
        # Remove 'x' or '×' suffix
        s = s.strip().upper().replace("X", "").replace("×", "")
        try:
            lev = int(float(s))
            if lev < 10 or lev > 20:
                raise ParseError(f"Leverage {lev} out of range [10, 20]")
            return lev
        except ValueError:
            raise ParseError(f"Invalid leverage: {s}")

    @staticmethod
    def _extract_notional(s: str) -> float:
        """Extract notional USD value"""
        # Remove $ and commas
        s = s.strip().replace("$", "").replace(",", "")
        try:
            notional = float(s)
            if notional <= 0:
                raise ParseError(f"Notional must be positive: {notional}")
            return notional
        except ValueError:
            raise ParseError(f"Invalid notional: {s}")

    @staticmethod
    def _extract_price(text: str, keywords: list[str]) -> Optional[float]:
        """Extract price following specific keywords"""
        text_upper = text.upper()
        for kw in keywords:
            kw_upper = kw.upper()
            # Look for patterns like "TP 36000", "TP=36000", "TP: 36000", "TP $36000"
            patterns = [
                rf"{kw_upper}\s*[:=]?\s*\$?\s*([\d,]+\.?\d*)",
                rf"{kw_upper}\s+([\d,]+\.?\d*)",
            ]
            for pattern in patterns:
                match = re.search(pattern, text_upper)
                if match:
                    price_str = match.group(1).replace(",", "")
                    try:
                        return float(price_str)
                    except ValueError:
                        continue
        return None

    @staticmethod
    def _extract_exit_plan(s: str) -> tuple[float, float]:
        """Extract TP and SL from exit plan string"""
        # Look for TP (Take Profit)
        tp = OutputParser._extract_price(s, ["TP", "TAKE PROFIT", "T/P", "TAKEPROFIT"])
        if tp is None:
            raise ParseError(f"TP not found in exit plan: {s}")

        # Look for SL (Stop Loss)
        sl = OutputParser._extract_price(
            s, ["SL", "STOP LOSS", "S/L", "STOPLOSS", "STOP", "INVALIDATION"]
        )
        if sl is None:
            raise ParseError(f"SL not found in exit plan: {s}")

        return tp, sl

    @staticmethod
    def parse_decision(text: str) -> Decision:
        """
        Parse LLM output into a Decision object.

        Expected format:
        SIDE | COIN | LEVERAGE | NOTIONAL | EXIT PLAN | UNREALIZED P&L

        Example:
        LONG | BTC | 15x | $2000 | TP 36000; SL 32000 | +$120

        Args:
            text: Raw LLM output text

        Returns:
            Decision object

        Raises:
            ParseError: If parsing fails
        """
        try:
            # Extract first valid line
            line = OutputParser._extract_first_line(text)

            # Split by pipe
            parts = [p.strip() for p in line.split("|")]
            if len(parts) < 5:
                raise ParseError(f"Expected at least 5 fields, got {len(parts)}: {line}")

            # Parse each field
            side = OutputParser._extract_side(parts[0])
            coin = OutputParser._extract_coin(parts[1])
            leverage = OutputParser._extract_leverage(parts[2])
            notional = OutputParser._extract_notional(parts[3])
            tp, sl = OutputParser._extract_exit_plan(parts[4])

            # Optional: UPL field
            raw_upl = parts[5] if len(parts) > 5 else None

            return Decision(
                side=side,
                coin=coin,
                leverage=leverage,
                notional=notional,
                tp=tp,
                sl=sl,
                raw_upl=raw_upl,
                raw_text=line,
            )

        except (IndexError, ValueError) as e:
            raise ParseError(f"Failed to parse decision: {e}") from e

    @staticmethod
    def is_hold_decision(text: str) -> bool:
        """
        Check if the decision is to HOLD current position.

        Returns True if text contains HOLD keyword and appears to be
        repeating current position info.
        """
        text_upper = text.upper()
        return "HOLD" in text_upper


# Convenience function
def parse_decision(text: str) -> Decision:
    """Parse LLM output into Decision object"""
    return OutputParser.parse_decision(text)
