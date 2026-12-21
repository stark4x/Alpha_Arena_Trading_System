# SPDX-FileCopyrightText: 2026 stark4x
# SPDX-License-Identifier: MIT

"""Core data models for the trading system"""

from dataclasses import dataclass, field
from typing import Optional
from enum import Enum


class Side(str, Enum):
    """Trading side"""

    LONG = "LONG"
    SHORT = "SHORT"


class Symbol(str, Enum):
    """Supported trading symbols"""

    BTC = "BTC"
    ETH = "ETH"
    SOL = "SOL"
    XRP = "XRP"
    DOGE = "DOGE"
    BNB = "BNB"


@dataclass
class Position:
    """Represents a trading position"""

    symbol: str
    side: Side
    size: float  # Contract size
    entry: float  # Entry price
    tp: float  # Take profit price
    sl: float  # Stop loss price
    leverage: int = 10
    unrealized_pnl: float = 0.0

    def update_pnl(self, current_price: float) -> None:
        """Update unrealized P&L based on current price"""
        if self.side == Side.LONG:
            self.unrealized_pnl = (current_price - self.entry) * self.size
        else:  # SHORT
            self.unrealized_pnl = (self.entry - current_price) * self.size


@dataclass
class Account:
    """Represents an agent's account state"""

    equity: float
    free_margin: float
    positions: dict[str, Position] = field(default_factory=dict)
    cumulative_fees: float = 0.0

    def get_position(self, symbol: str) -> Optional[Position]:
        """Get position for a symbol"""
        return self.positions.get(symbol)

    def has_position(self, symbol: str) -> bool:
        """Check if has position for a symbol"""
        return symbol in self.positions

    def add_position(self, position: Position) -> None:
        """Add or update a position"""
        self.positions[position.symbol] = position

    def remove_position(self, symbol: str) -> None:
        """Remove a position"""
        if symbol in self.positions:
            del self.positions[symbol]


@dataclass
class Decision:
    """Represents a parsed trading decision from LLM."""

    side: Side
    coin: str
    leverage: int
    notional: float  # USD value
    tp: float  # Take profit price
    sl: float  # Stop loss price
    risk_usd: Optional[float] = None
    confidence: Optional[float] = None
    raw_upl: Optional[str] = None
    raw_text: Optional[str] = None

    def __post_init__(self) -> None:
        """Validate decision after initialization."""
        if self.notional <= 0:
            raise ValueError(f"Notional {self.notional} must be positive")
        if self.tp <= 0 or self.sl <= 0:
            raise ValueError("TP and SL must be positive")


@dataclass
class MonkAction:
    """Represents a single Monk Mode action for a symbol."""

    symbol: str
    signal: str  # "hold" | "close" | "buy_to_enter" | "sell_to_enter"
    is_add: bool = False
    quantity: Optional[float] = None
    leverage: Optional[float] = None
    profit_target: Optional[float] = None
    stop_loss: Optional[float] = None
    invalidation_condition: Optional[str] = None
    risk_usd: Optional[float] = None
    confidence: Optional[float] = None
    justification: Optional[str] = None


@dataclass
class MarketSnapshot:
    """Market data snapshot for all symbols"""

    prices: dict[str, float]
    changes_24h: dict[str, float] = field(default_factory=dict)
    volumes_24h: dict[str, float] = field(default_factory=dict)
    timestamp: float = 0.0
    # Short-term returns (fractional, e.g. 0.01 = +1%)
    returns_5m: dict[str, float] = field(default_factory=dict)
    returns_15m: dict[str, float] = field(default_factory=dict)
    # Approximate short-term volumes (derived from rolling 24h volumes)
    volumes_5m: dict[str, float] = field(default_factory=dict)
    volumes_15m: dict[str, float] = field(default_factory=dict)
    volumes_1h: dict[str, float] = field(default_factory=dict)
    # Perpetual-specific context from metaAndAssetCtxs
    funding: dict[str, float] = field(default_factory=dict)
    open_interest: dict[str, float] = field(default_factory=dict)
    # Approximate open interest changes over different horizons (fractional)
    oi_change_1h: dict[str, float] = field(default_factory=dict)
    oi_change_4h: dict[str, float] = field(default_factory=dict)

    def get_price(self, symbol: str) -> Optional[float]:
        """Get price for a symbol"""
        return self.prices.get(symbol)


@dataclass
class TradeEvent:
    """Represents a trade execution event"""

    agent_name: str
    symbol: str
    side: Side
    size: float
    price: float
    leverage: int
    notional: float
    tp: float
    sl: float
    order_id: str
    timestamp: float
    fee: float = 0.0

    def to_dict(self) -> dict:
        """Convert to dictionary for logging"""
        return {
            "agent": self.agent_name,
            "symbol": self.symbol,
            "side": self.side.value,
            "size": self.size,
            "price": self.price,
            "leverage": self.leverage,
            "notional": self.notional,
            "tp": self.tp,
            "sl": self.sl,
            "order_id": self.order_id,
            "timestamp": self.timestamp,
            "fee": self.fee,
        }


@dataclass
class AgentConfig:
    """Configuration for a single agent"""

    name: str
    model: str
    api_key_env: str
    wallet_env: str
    start_equity: float
    enabled: bool = True
    account_address: Optional[str] = None
    account_address_env: Optional[str] = None

    def __post_init__(self) -> None:
        """Validate configuration"""
        if self.start_equity <= 0:
            raise ValueError(f"start_equity must be positive, got {self.start_equity}")
