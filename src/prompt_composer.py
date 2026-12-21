# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Compose prompts for LLM agents."""

from typing import Optional, Sequence

from src.models import Account, MarketSnapshot, Position


DEFAULT_SYSTEM_PROMPT_TEMPLATE = (
    "你是一名自治的交易代理人。请在 Hyperliquid 上交易 {symbols} 永续合约。"
    "系统会提供账户净值、可用保证金与持仓信息。每一笔持仓必须包含明确的止盈 (TP) 和"
    "止损 (SL) 价格，且需要使用 {lev_min}×–{lev_max}× 杠杆。仅输出一行指令，格式：\n\n"
    "SIDE | COIN | LEVERAGE | NOTIONAL | EXIT PLAN | UNREALIZED P&L\n\n"
    "其中：SIDE 为 LONG/SHORT；COIN 必须来自列表 {symbols_list}；LEVERAGE 为整数"
    "（{lev_min}–{lev_max}）；NOTIONAL 为美元金额；EXIT PLAN 需要同时包含 TP <price> 与"
    "SL <price>；UNREALIZED P&L 可使用估算值（如 +$120）。若继续持有，请复述当前持仓要素，"
    "并避免额外解释。"
)


class PromptComposer:
    """Composes prompts for LLM agents with market data and account state"""

    def __init__(
        self,
        symbols: Sequence[str],
        leverage_range: Optional[tuple[int, int]] = None,
        system_prompt: Optional[str] = None,
        output_mode: str = "legacy_line",
    ):
        """
        Initialize prompt composer.

        Args:
            symbols: Tradable symbols configured for the run. For synthetic or
                namespaced assets (e.g. ``xyz:TSLA`` on Hyperliquid), the
                original casing is preserved so that prompts, market data, and
                decisions all refer to the same symbol strings.
            leverage_range: (min, max) leverage settings.
            system_prompt: Optional override for system prompt text.
            output_mode: Output mode, e.g. 'legacy_line' or 'monk_json'.
        """
        self.symbols = [str(symbol) for symbol in symbols]
        lev_min, lev_max = (10, 20)
        if leverage_range:
            lev_min, lev_max = leverage_range
        symbols_joined = "、".join(self.symbols)
        symbols_list = "{" + ", ".join(self.symbols) + "}"
        self.system_prompt = system_prompt or DEFAULT_SYSTEM_PROMPT_TEMPLATE.format(
            symbols=symbols_joined,
            symbols_list=symbols_list,
            lev_min=lev_min,
            lev_max=lev_max,
        )
        self.output_mode = output_mode
        self.leverage_range = (lev_min, lev_max)

    @staticmethod
    def _format_price(price: float, decimals: int = 2) -> str:
        """Format price with appropriate decimals"""
        if price >= 1000:
            return f"${price:,.0f}"
        elif price >= 1:
            return f"${price:.2f}"
        else:
            return f"${price:.4f}"

    @staticmethod
    def _format_percentage(value: float) -> str:
        """Format percentage change"""
        sign = "+" if value >= 0 else ""
        return f"{sign}{value:.2f}%"

    @staticmethod
    def _format_position(pos: Position, current_price: float) -> str:
        """Format position information"""
        # Update UPL with current price
        pos.update_pnl(current_price)
        upl_sign = "+" if pos.unrealized_pnl >= 0 else ""

        return (
            f"- {pos.symbol}: {pos.side.value} {pos.size:.4f} @ "
            f"{PromptComposer._format_price(pos.entry)} | "
            f"UPL=${upl_sign}{pos.unrealized_pnl:.2f} | "
            f"TP={PromptComposer._format_price(pos.tp)} | "
            f"SL={PromptComposer._format_price(pos.sl)}"
        )

    def compose_observation(
        self,
        account: Account,
        market: MarketSnapshot,
        cumulative_fees: float = 0.0,
        last_tick_fee: float = 0.0,
    ) -> str:
        """
        Compose observation fragment with current market and account state.

        Args:
            account: Current account state
            market: Market snapshot with prices
            cumulative_fees: Total fees paid
            last_tick_fee: Fee from last tick

        Returns:
            Formatted observation string
        """
        lines = []

        # [Prices] section
        lines.append("[Prices]")
        price_parts = []
        for symbol in self.symbols:
            price = market.get_price(symbol)
            if price:
                price_parts.append(f"{symbol}={self._format_price(price)}")
        lines.append(", ".join(price_parts))

        # Optional: 1h changes (computed from price history)
        if market.changes_24h:
            change_parts = []
            for symbol in self.symbols:
                change = market.changes_24h.get(symbol)
                if change is not None:
                    # changes_24h now holds an approximate 1h return (fractional)
                    change_parts.append(f"{symbol}={self._format_percentage(change * 100)}")
            if change_parts:
                lines.append("1h Δ% (approx): " + ", ".join(change_parts))

        # Optional: short-term volumes (approximate, derived from rolling 24h volume)
        vol_st_parts = []
        vol_1h_parts = []
        has_v5 = hasattr(market, "volumes_5m")
        has_v15 = hasattr(market, "volumes_15m")
        has_v1h = hasattr(market, "volumes_1h")
        if has_v5 or has_v15 or has_v1h:
            for symbol in self.symbols:
                v5 = market.volumes_5m.get(symbol) if has_v5 else None
                v15 = market.volumes_15m.get(symbol) if has_v15 else None
                pieces = []
                if v5 is not None:
                    pieces.append(f"5m {v5:.0f}")
                if v15 is not None:
                    pieces.append(f"15m {v15:.0f}")
                if pieces:
                    vol_st_parts.append(f"{symbol}=" + " / ".join(pieces))
                if has_v1h:
                    v1h = market.volumes_1h.get(symbol)
                    if v1h is not None:
                        vol_1h_parts.append(f"{symbol}={v1h:.0f}")
        if vol_st_parts:
            lines.append("Recent Volume (approx): " + ", ".join(vol_st_parts))
        if vol_1h_parts:
            lines.append("1h Volume (approx): " + ", ".join(vol_1h_parts))

        # Optional: short-term returns (approximate intraday structure)
        st_parts = []
        for symbol in self.symbols:
            r5 = market.returns_5m.get(symbol) if hasattr(market, "returns_5m") else None
            r15 = market.returns_15m.get(symbol) if hasattr(market, "returns_15m") else None
            if r5 is None and r15 is None:
                continue
            pieces = []
            if r5 is not None:
                pieces.append(f"5m {self._format_percentage(r5 * 100)}")
            if r15 is not None:
                pieces.append(f"15m {self._format_percentage(r15 * 100)}")
            if pieces:
                st_parts.append(f"{symbol}=" + " / ".join(pieces))
        if st_parts:
            lines.append("Short-term Δ% (approx): " + ", ".join(st_parts))

        # Optional: perpetual funding & open interest (from metaAndAssetCtxs)
        funding_parts = []
        oi_parts = []
        has_funding = hasattr(market, "funding")
        has_oi = hasattr(market, "open_interest")
        if has_funding or has_oi:
            for symbol in self.symbols:
                if has_funding and symbol in market.funding:
                    funding_parts.append(f"{symbol}={market.funding[symbol]:.6f}")
                if has_oi and symbol in market.open_interest:
                    oi_parts.append(f"{symbol}={market.open_interest[symbol]:.0f}")
        if funding_parts:
            lines.append("Funding (per period): " + ", ".join(funding_parts))
        if oi_parts:
            lines.append("Open Interest (contracts): " + ", ".join(oi_parts))

        # Optional: approximate OI changes (for divergence/positioning context)
        oi_change_parts = []
        has_oi1 = hasattr(market, "oi_change_1h")
        has_oi4 = hasattr(market, "oi_change_4h")
        if has_oi1 or has_oi4:
            for symbol in self.symbols:
                c1 = market.oi_change_1h.get(symbol) if has_oi1 else None
                c4 = market.oi_change_4h.get(symbol) if has_oi4 else None
                if c1 is None and c4 is None:
                    continue
                pieces = []
                if c1 is not None:
                    pieces.append(f"1h {self._format_percentage(c1 * 100)}")
                if c4 is not None:
                    pieces.append(f"4h {self._format_percentage(c4 * 100)}")
                if pieces:
                    oi_change_parts.append(f"{symbol}=" + " / ".join(pieces))
        if oi_change_parts:
            lines.append("OI Δ% (approx): " + ", ".join(oi_change_parts))

        lines.append("")

        # [Portfolio] section
        lines.append("[Portfolio]")
        lines.append(f"Equity=${account.equity:,.2f}, FreeMargin=${account.free_margin:,.2f}")
        lines.append("Positions:")

        # Show all symbols, even if no position
        for symbol in self.symbols:
            pos = account.get_position(symbol)
            if pos:
                price = market.get_price(symbol)
                if price:
                    lines.append(self._format_position(pos, price))
            else:
                lines.append(f"- {symbol}: NONE")

        lines.append("")

        # [Fees] section
        lines.append("[Fees]")
        lines.append(f"Cumulative=${cumulative_fees:.2f} | LastTick=${last_tick_fee:.2f}")

        lines.append("")

        # [Instruction] reminder
        if self.output_mode == "legacy_line":
            lines.append("[Instruction]")
            lines.append(
                "仅输出一行 "
                "`SIDE|COIN|LEVERAGE|NOTIONAL|EXIT PLAN|UPL`,若继续持有,请重复当前持仓要素。"
            )

        return "\n".join(lines)

    def compose_full_prompt(
        self,
        account: Account,
        market: MarketSnapshot,
        cumulative_fees: float = 0.0,
        last_tick_fee: float = 0.0,
    ) -> str:
        """
        Compose full prompt with system prompt + observation.

        Args:
            account: Current account state
            market: Market snapshot
            cumulative_fees: Total fees paid
            last_tick_fee: Fee from last tick

        Returns:
            Complete prompt string
        """
        observation = self.compose_observation(
            account=account,
            market=market,
            cumulative_fees=cumulative_fees,
            last_tick_fee=last_tick_fee,
        )

        return f"{self.system_prompt}\n\n{observation}"


# Convenience function
def compose_prompt(
    account: Account,
    market: MarketSnapshot,
    symbols: Sequence[str],
    leverage_range: Optional[tuple[int, int]] = None,
    system_prompt: Optional[str] = None,
    cumulative_fees: float = 0.0,
    last_tick_fee: float = 0.0,
    output_mode: str = "legacy_line",
) -> str:
    """Compose full prompt for LLM agent"""
    composer = PromptComposer(
        symbols=symbols,
        leverage_range=leverage_range,
        system_prompt=system_prompt,
        output_mode=output_mode,
    )
    return composer.compose_full_prompt(account, market, cumulative_fees, last_tick_fee)
