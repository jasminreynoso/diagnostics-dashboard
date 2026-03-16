"""Pydantic models for diagnostics pipeline inputs and outputs."""

from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class OrderBookLevel(BaseModel):
    """Single order book price level in cents."""

    price_cents: int
    qty: int


class OrderBookSnapshot(BaseModel):
    """Order book snapshot with bids for YES and NO contracts."""

    ts_ms: int
    yes_bids: List[OrderBookLevel]
    no_bids: List[OrderBookLevel]

    def _best_bid(self, levels: List[OrderBookLevel]) -> Optional[int]:
        if not levels:
            return None
        return max(level.price_cents for level in levels)

    @property
    def best_yes_bid(self) -> Optional[int]:
        """Best YES bid in cents."""
        return self._best_bid(self.yes_bids)

    @property
    def best_no_bid(self) -> Optional[int]:
        """Best NO bid in cents."""
        return self._best_bid(self.no_bids)

    @property
    def best_yes_ask(self) -> Optional[int]:
        """Best YES ask implied from NO bids."""
        if self.best_no_bid is None:
            return None
        return 100 - self.best_no_bid

    @property
    def best_no_ask(self) -> Optional[int]:
        """Best NO ask implied from YES bids."""
        if self.best_yes_bid is None:
            return None
        return 100 - self.best_yes_bid

    @property
    def mid_yes(self) -> Optional[float]:
        """Mid price for YES in cents."""
        if self.best_yes_bid is None or self.best_yes_ask is None:
            return None
        return (self.best_yes_bid + self.best_yes_ask) / 2.0

    @property
    def spread_yes(self) -> Optional[float]:
        """YES bid-ask spread in cents."""
        if self.best_yes_bid is None or self.best_yes_ask is None:
            return None
        return float(self.best_yes_ask - self.best_yes_bid)


class TradePrint(BaseModel):
    """Trade print for YES or NO contracts."""

    ts_ms: int
    price_cents: int
    qty: int
    side: str

    @field_validator("side")
    @classmethod
    def _validate_side(cls, value: str) -> str:
        side = value.upper()
        if side not in {"YES", "NO"}:
            raise ValueError("side must be YES or NO")
        return side


class MarketState(BaseModel):
    """Current market state payload used in diagnostics."""

    market_ticker: str
    category: str
    ts_ms: int
    orderbook: OrderBookSnapshot
    recent_trades: List[TradePrint]


class StrategyIntent(BaseModel):
    """Strategy intent payload for sizing evaluation."""

    strategy_id: str
    market_ticker: str
    category: str
    side: str
    p_hat: float
    p_implied: float
    edge_net_before_slippage: float
    uncertainty: float
    target_notional_usd: float
    notes: List[str] = Field(default_factory=list)

    @field_validator("side")
    @classmethod
    def _validate_side(cls, value: str) -> str:
        side = value.upper()
        if side not in {"YES", "NO"}:
            raise ValueError("side must be YES or NO")
        return side


class LiquidityGateResult(BaseModel):
    """Liquidity gate output payload."""

    gate_pass: bool
    liquidity_score: float
    components: Dict[str, float]
    slippage_bps: float
    slippage_pct: float
    edge_retention_estimate: float
    reasons: List[str]
    would_block: bool
    size_adjustment_if_enabled: float


class RepricingGateResult(BaseModel):
    """Repricing gate output payload."""

    gate_pass: bool
    is_in_no_trade_window: bool
    window_type: Optional[str]
    time_to_event_seconds: Optional[int]
    median_stabilization_s: Optional[float]
    p75_stabilization_s: Optional[float]
    reasons: List[str]


class ClusterGateResult(BaseModel):
    """Cluster exposure gate output payload."""

    gate_pass: bool
    cluster_id: str
    cluster_exposure_frac: float
    cluster_cap_frac: float
    reasons: List[str]
