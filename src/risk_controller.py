# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Risk control and validation for trading decisions."""

from typing import Optional, Tuple
from enum import Enum

from src.models import Decision, Account, Side


class ValidationResult(str, Enum):
    """Result of risk validation"""

    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    ADJUST = "ADJUST"


class RiskController:
    """
    Validates trading decisions against risk rules.

    Hard validation rules (configurable via risk settings):
    - Leverage must be within [min_leverage, max_leverage]
    - Notional > 0 and required margin <= equity * max_margin_utilization
    - Account must have sufficient free margin and respect cash_buffer_ratio
    - Must have both TP and SL with correct price relationships
    - Optional confidence requirement and minimum reward/risk ratio
    - Optional no-pyramiding rule (one position per symbol at a time)
    - Optional enforcement that risk_usd matches a fraction of margin
    - Optional kill switch on max drawdown (handled at scheduler level)

    Typical Monk Mode settings (see monk_* configs):
    - min_leverage=2, max_leverage=10
    - min_confidence=0.7 (reject trades below this confidence)
    - min_rr=1.5 (require reward/risk >= 1.5)
    - enforce_risk_fraction=True and risk_usd in [0.2, 0.9] * margin
    """

    def __init__(
        self,
        max_margin_utilization: float = 0.5,
        max_positions_per_agent: int = 6,
        no_pyramiding: bool = True,
        cash_buffer_ratio: float = 0.3,
        kill_switch_drawdown: Optional[float] = 0.8,
        allow_adjust: bool = False,
        min_leverage: int = 10,
        max_leverage: int = 20,
        min_confidence: Optional[float] = None,
        min_rr: Optional[float] = None,
        enforce_risk_fraction: bool = False,
    ):
        """
        Initialize risk controller.

        Args:
            max_margin_utilization: Max margin per trade as fraction of equity (default: 0.5)
            max_positions_per_agent: Max concurrent positions (default: 6)
            no_pyramiding: Prohibit adding to existing positions (default: True)
            cash_buffer_ratio: Min free margin ratio to maintain (default: 0.3)
            kill_switch_drawdown: Max drawdown before halting (default: 0.8)
            allow_adjust: Allow auto-adjustment of notional if too large (default: False).
            min_leverage: Minimum allowed leverage (inclusive).
            max_leverage: Maximum allowed leverage (inclusive).
        """
        self.max_margin_utilization = max_margin_utilization
        self.max_positions_per_agent = max_positions_per_agent
        self.no_pyramiding = no_pyramiding
        self.cash_buffer_ratio = cash_buffer_ratio
        self.kill_switch_drawdown = kill_switch_drawdown
        self.allow_adjust = allow_adjust
        self.min_leverage = min_leverage
        self.max_leverage = max_leverage
        self.min_confidence = min_confidence
        self.min_rr = min_rr
        self.enforce_risk_fraction = enforce_risk_fraction

    def _calculate_required_margin(self, notional: float, leverage: int) -> float:
        """Calculate required margin for a trade"""
        return notional / leverage

    def _validate_leverage(self, decision: Decision) -> Tuple[bool, Optional[str]]:
        """Validate leverage is within allowed range"""
        if decision.leverage < self.min_leverage or decision.leverage > self.max_leverage:
            return (
                False,
                f"Leverage {decision.leverage} out of range "
                f"[{self.min_leverage}, {self.max_leverage}]",
            )
        return True, None

    def _validate_confidence(self, decision: Decision) -> Tuple[bool, Optional[str]]:
        """Validate confidence score if provided.

        When confidence is supplied, it must be within [0, 1]. If a minimum
        confidence is configured, enforce it here.
        """
        if decision.confidence is None:
            return True, None

        if decision.confidence < 0.0 or decision.confidence > 1.0:
            return False, f"Confidence {decision.confidence:.2f} out of range [0.0, 1.0]"

        if self.min_confidence is not None and self.min_confidence > 0:
            if decision.confidence < self.min_confidence:
                return (
                    False,
                    f"Confidence {decision.confidence:.2f} below minimum {self.min_confidence:.2f}",
                )

        return True, None

    def _validate_rr(
        self,
        decision: Decision,
        mark_price: float,
        min_rr: Optional[float],
    ) -> Tuple[bool, Optional[str]]:
        """Validate reward/risk ratio if a minimum is specified."""
        if min_rr is None or min_rr <= 0:
            return True, None

        if decision.side == Side.LONG:
            risk_dist = mark_price - decision.sl
            reward_dist = decision.tp - mark_price
        else:
            risk_dist = decision.sl - mark_price
            reward_dist = mark_price - decision.tp

        if risk_dist <= 0 or reward_dist <= 0:
            return False, "Invalid TP/SL distances for reward/risk check"

        rr = reward_dist / risk_dist
        if rr < min_rr:
            return False, f"Reward/risk {rr:.2f} below minimum {min_rr:.2f}"

        return True, None

    def _validate_tp_sl_prices(
        self, decision: Decision, mark_price: float
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate TP and SL prices are correctly positioned.

        For LONG: SL < mark_price < TP
        For SHORT: TP < mark_price < SL
        """
        if decision.side == Side.LONG:
            if decision.sl >= mark_price:
                return False, f"LONG SL {decision.sl} must be < mark price {mark_price}"
            if decision.tp <= mark_price:
                return False, f"LONG TP {decision.tp} must be > mark price {mark_price}"
        else:  # SHORT
            if decision.tp >= mark_price:
                return False, f"SHORT TP {decision.tp} must be < mark price {mark_price}"
            if decision.sl <= mark_price:
                return False, f"SHORT SL {decision.sl} must be > mark price {mark_price}"

        return True, None

    def _validate_margin(
        self, decision: Decision, account: Account
    ) -> Tuple[bool, Optional[str], Optional[float]]:
        """
        Validate sufficient margin is available.

        Returns:
            (is_valid, error_message, adjusted_notional)
        """
        required_margin = self._calculate_required_margin(decision.notional, decision.leverage)
        max_allowed_margin = account.equity * self.max_margin_utilization

        # Check if required margin exceeds max allowed
        if required_margin > max_allowed_margin:
            if self.allow_adjust:
                # Adjust notional to fit within max allowed margin
                adjusted_notional = max_allowed_margin * decision.leverage
                return True, None, adjusted_notional
            else:
                return (
                    False,
                    f"Required margin ${required_margin:.2f} exceeds max allowed "
                    f"${max_allowed_margin:.2f} ({self.max_margin_utilization * 100}% of equity)",
                    None,
                )

        # Check if account has sufficient free margin
        if account.free_margin < required_margin:
            return (
                False,
                f"Insufficient free margin: need ${required_margin:.2f}, "
                f"have ${account.free_margin:.2f}",
                None,
            )

        return True, None, None

    def _validate_risk_budget(self, decision: Decision) -> Tuple[bool, Optional[str]]:
        """Validate that risk_usd is consistent with margin if enforcement is enabled.

        In Monk Mode, risk_usd is expected to be approximately margin * r,
        where r is in [0.2, 0.9]. This method enforces that range when
        enforce_risk_fraction is True and risk_usd is provided.
        """
        if not self.enforce_risk_fraction:
            return True, None

        if decision.risk_usd is None:
            return False, "Missing risk_usd for decision with enforced risk fraction"

        margin = self._calculate_required_margin(decision.notional, decision.leverage)
        if margin <= 0:
            return False, "Invalid margin for risk_usd validation"

        fraction = decision.risk_usd / margin
        if fraction < 0.2 or fraction > 0.9:
            return (
                False,
                f"risk_usd {decision.risk_usd:.2f} inconsistent with margin {margin:.2f} "
                f"(fraction {fraction:.2f} outside [0.2, 0.9])",
            )

        return True, None

    def _validate_cash_buffer(
        self, decision: Decision, account: Account
    ) -> Tuple[bool, Optional[str]]:
        """Validate cash buffer will be maintained after trade"""
        required_margin = self._calculate_required_margin(decision.notional, decision.leverage)
        free_margin_after = account.free_margin - required_margin

        if free_margin_after / account.equity < self.cash_buffer_ratio:
            return (
                False,
                f"Cash buffer violation: free margin after trade "
                f"${free_margin_after:.2f} < {self.cash_buffer_ratio * 100}% of equity",
            )

        return True, None

    def _validate_no_pyramiding(
        self, decision: Decision, account: Account
    ) -> Tuple[bool, Optional[str]]:
        """Validate no pyramiding rule"""
        if not self.no_pyramiding:
            return True, None

        if account.has_position(decision.coin):
            return (
                False,
                f"Pyramiding prohibited: already have position in {decision.coin}",
            )

        return True, None

    def _validate_max_positions(self, account: Account) -> Tuple[bool, Optional[str]]:
        """Validate max positions limit"""
        if len(account.positions) >= self.max_positions_per_agent:
            return (
                False,
                f"Max positions limit reached: {len(account.positions)}/{self.max_positions_per_agent}",
            )

        return True, None

    def validate(
        self,
        decision: Decision,
        account: Account,
        mark_price: float,
    ) -> Tuple[ValidationResult, Optional[str], Optional[Decision]]:
        """
        Validate a trading decision against all risk rules.

        Args:
            decision: Trading decision to validate
            account: Current account state
            mark_price: Current market price for the symbol

        Returns:
            Tuple of (result, reason, adjusted_decision)
            - result: ACCEPT, REJECT, or ADJUST
            - reason: Error message if rejected, None otherwise
            - adjusted_decision: Modified decision if adjusted, None otherwise
        """
        # 1. Validate leverage
        valid, reason = self._validate_leverage(decision)
        if not valid:
            return ValidationResult.REJECT, reason, None

        # 2. Validate TP/SL prices
        valid, reason = self._validate_tp_sl_prices(decision, mark_price)
        if not valid:
            return ValidationResult.REJECT, reason, None

        # 3. Validate confidence range (if provided)
        valid, reason = self._validate_confidence(decision)
        if not valid:
            return ValidationResult.REJECT, reason, None

        # 4. Optional reward/risk check.
        # Callers that require a minimum R/R should pass mark_price again
        # via a wrapper that sets min_rr; here we keep the interface
        # backward compatible by skipping when not configured.
        min_rr = self.min_rr
        valid, reason = self._validate_rr(decision, mark_price, min_rr)
        if not valid:
            return ValidationResult.REJECT, reason, None

        # 5. Validate margin
        valid, reason, adjusted_notional = self._validate_margin(decision, account)
        if not valid:
            return ValidationResult.REJECT, reason, None

        # If adjusted, create new decision
        adjusted_decision = None
        if adjusted_notional is not None:
            adjusted_decision = Decision(
                side=decision.side,
                coin=decision.coin,
                leverage=decision.leverage,
                notional=adjusted_notional,
                tp=decision.tp,
                sl=decision.sl,
                risk_usd=decision.risk_usd,
                confidence=decision.confidence,
                raw_upl=decision.raw_upl,
                raw_text=decision.raw_text,
            )
            # Continue validation with adjusted decision
            decision = adjusted_decision

        # 6. Optional risk budget check (risk_usd vs margin)
        valid, reason = self._validate_risk_budget(decision)
        if not valid:
            return ValidationResult.REJECT, reason, None

        # 7. Validate cash buffer
        valid, reason = self._validate_cash_buffer(decision, account)
        if not valid:
            return ValidationResult.REJECT, reason, None

        # 8. Validate no pyramiding
        valid, reason = self._validate_no_pyramiding(decision, account)
        if not valid:
            return ValidationResult.REJECT, reason, None

        # 9. Validate max positions
        valid, reason = self._validate_max_positions(account)
        if not valid:
            return ValidationResult.REJECT, reason, None

        # All validations passed
        if adjusted_decision:
            return ValidationResult.ADJUST, None, adjusted_decision
        else:
            return ValidationResult.ACCEPT, None, None
