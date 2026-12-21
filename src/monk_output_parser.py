# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Parser for Monk Mode JSON trading output.

This parser expects the model to return a single JSON object mapping
each tradable symbol to an action descriptor, for example:

{
  "BTC": {
    "coin": "BTC",
    "signal": "buy_to_enter",
    "is_add": false,
    "quantity": 0.5,
    "leverage": 5,
    "profit_target": 75000.0,
    "stop_loss": 68000.0,
    "invalidation_condition": "...",
    "risk_usd": 500.0,
    "confidence": 0.82,
    "justification": "..."
  }
}
"""

from __future__ import annotations

import json
from typing import Dict

from src.models import MonkAction
from src.output_parser import ParseError


class MonkJSONParser:
    """Parses Monk Mode JSON output into structured MonkAction objects."""

    VALID_SIGNALS = {"hold", "close", "buy_to_enter", "sell_to_enter"}

    @staticmethod
    def _strip_code_fences(text: str) -> str:
        """
        Remove leading/trailing Markdown-style code fences from model output.

        Some models occasionally wrap JSON in ```json ... ```; this helper
        strips such fences so that a strict JSON parser can consume the body.
        """
        s = text.strip()

        # Strip opening fence line: ``` or ```json (case-insensitive)
        if s.startswith("```"):
            newline_idx = s.find("\n")
            if newline_idx != -1:
                s = s[newline_idx + 1 :].lstrip()
            else:
                # Edge case: only a single fence line
                s = ""

        # Strip trailing fence if present
        if s.endswith("```"):
            fence_idx = s.rfind("```")
            s = s[:fence_idx].rstrip()

        return s

    def parse_actions(self, text: str) -> Dict[str, MonkAction]:
        """
        Parse raw model output into symbol -> MonkAction mapping.

        The model must return a single JSON object and nothing else.
        """
        cleaned = self._strip_code_fences(text)
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ParseError(f"Invalid JSON output: {exc}") from exc

        if not isinstance(data, dict):
            raise ParseError("Top-level JSON must be an object mapping symbol -> action")

        actions: Dict[str, MonkAction] = {}

        for symbol, raw_action in data.items():
            if not isinstance(raw_action, dict):
                raise ParseError(f"Action for {symbol} must be a JSON object")

            # Prefer explicit coin field, fall back to key
            coin = raw_action.get("coin") or symbol
            if not isinstance(coin, str) or not coin.strip():
                raise ParseError(f"Invalid coin field for {symbol}")
            coin = coin.strip()

            signal_raw = raw_action.get("signal")
            if not isinstance(signal_raw, str):
                raise ParseError(f"Missing or invalid signal for {coin}")
            signal = signal_raw.strip()
            if signal not in self.VALID_SIGNALS:
                raise ParseError(f"Invalid signal '{signal}' for {coin}")

            is_add = bool(raw_action.get("is_add", False))

            quantity_val = None
            if "quantity" in raw_action and raw_action["quantity"] is not None:
                try:
                    quantity_val = float(raw_action["quantity"])
                except (TypeError, ValueError) as exc:
                    raise ParseError(f"Invalid quantity for {coin}") from exc

            leverage_val = None
            if "leverage" in raw_action and raw_action["leverage"] is not None:
                try:
                    leverage_val = float(raw_action["leverage"])
                except (TypeError, ValueError) as exc:
                    raise ParseError(f"Invalid leverage for {coin}") from exc

            profit_target_val = None
            if "profit_target" in raw_action and raw_action["profit_target"] is not None:
                try:
                    profit_target_val = float(raw_action["profit_target"])
                except (TypeError, ValueError) as exc:
                    raise ParseError(f"Invalid profit_target for {coin}") from exc

            stop_loss_val = None
            if "stop_loss" in raw_action and raw_action["stop_loss"] is not None:
                try:
                    stop_loss_val = float(raw_action["stop_loss"])
                except (TypeError, ValueError) as exc:
                    raise ParseError(f"Invalid stop_loss for {coin}") from exc

            # For entry/add signals we require positive quantity, leverage, TP and SL.
            # For HOLD/CLOSE, these fields are optional and may be omitted or zero.
            if signal in {"buy_to_enter", "sell_to_enter"}:
                if quantity_val is None:
                    raise ParseError(f"Missing quantity for {coin} {signal}")
                if quantity_val <= 0:
                    raise ParseError(f"Quantity for {coin} must be positive")
                if leverage_val is None:
                    raise ParseError(f"Missing leverage for {coin} {signal}")
                if profit_target_val is None or stop_loss_val is None:
                    raise ParseError(f"Missing profit_target or stop_loss for {coin} {signal}")

            invalidation_condition = raw_action.get("invalidation_condition")
            if invalidation_condition is not None:
                invalidation_condition = str(invalidation_condition)

            risk_usd_val = None
            if "risk_usd" in raw_action and raw_action["risk_usd"] is not None:
                try:
                    risk_usd_val = float(raw_action["risk_usd"])
                except (TypeError, ValueError) as exc:
                    raise ParseError(f"Invalid risk_usd for {coin}") from exc

            confidence_val = None
            if "confidence" in raw_action and raw_action["confidence"] is not None:
                try:
                    confidence_val = float(raw_action["confidence"])
                except (TypeError, ValueError) as exc:
                    raise ParseError(f"Invalid confidence for {coin}") from exc

            justification = raw_action.get("justification")
            if justification is not None:
                justification = str(justification)

            actions[coin] = MonkAction(
                symbol=coin,
                signal=signal,
                is_add=is_add,
                quantity=quantity_val,
                leverage=leverage_val,
                profit_target=profit_target_val,
                stop_loss=stop_loss_val,
                invalidation_condition=invalidation_condition,
                risk_usd=risk_usd_val,
                confidence=confidence_val,
                justification=justification,
            )

        return actions


def parse_monk_actions(text: str) -> Dict[str, MonkAction]:
    """Convenience wrapper to parse Monk Mode JSON output."""
    return MonkJSONParser().parse_actions(text)
