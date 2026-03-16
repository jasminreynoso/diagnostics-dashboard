"""Liquidity diagnostics engine and slippage simulation."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Dict, List, Optional, Tuple

import numpy as np

from diagnostics.config import DiagnosticsConfig
from diagnostics.models import (
    LiquidityGateResult,
    MarketState,
    OrderBookSnapshot,
    StrategyIntent,
)
from diagnostics.orderbook_math import (
    compute_depth_band_usd,
    derive_best_bid_ask_mid_spread,
    simulate_fill_avg_price,
)
from diagnostics.regime import apply_regime_penalties, get_regime_features
from diagnostics.storage import DiagnosticsStorage


@dataclass(frozen=True)
class LiquidityComponents:
    """Liquidity component values for scoring."""

    normalized_depth: float
    inverse_spread: float
    stability_factor: float
    trade_intensity_factor: float

    def as_dict(self) -> Dict[str, float]:
        return {
            "normalized_depth": self.normalized_depth,
            "inverse_spread": self.inverse_spread,
            "stability_factor": self.stability_factor,
            "trade_intensity_factor": self.trade_intensity_factor,
        }


def _to_yes_price(trade_side: str, price_cents: int) -> float:
    if trade_side.upper() == "YES":
        return float(price_cents)
    return float(100 - price_cents)


def simulate_slippage_pct(
    orderbook: OrderBookSnapshot,
    side: str,
    target_notional_usd: float,
) -> Tuple[float, float]:
    """Simulate slippage in pct and bps for a notional trade."""
    metrics = derive_best_bid_ask_mid_spread(orderbook)
    mid = metrics["mid_yes"] if side.upper() == "YES" else metrics["mid_no"]
    if mid is None or mid <= 0:
        return 0.0, 0.0

    qty_needed = target_notional_usd / (mid / 100.0)
    fill_price = simulate_fill_avg_price(orderbook, side, qty_needed)
    if fill_price is None:
        return 0.0, 0.0

    slippage_pct = abs((fill_price - mid) / mid)
    slippage_bps = slippage_pct * 10000.0
    return slippage_pct, slippage_bps


class LiquidityDiagnosticsEngine:
    """Compute liquidity scores and gating decisions."""

    def __init__(self, config: Optional[DiagnosticsConfig] = None) -> None:
        self.config = config or DiagnosticsConfig.from_env()

    def score_market(
        self,
        state: MarketState,
        intent: StrategyIntent,
        regime_features: Optional[Dict[str, float]] = None,
        storage: Optional[DiagnosticsStorage] = None,
        min_score_override: Optional[float] = None,
    ) -> LiquidityGateResult:
        """Score liquidity and return gating result."""
        cfg = self.config
        overrides = cfg.thresholds_for_category(intent.category)
        min_score = float(overrides.get("min_liq_score", cfg.min_liq_score_default))
        max_slippage = float(overrides.get("max_slippage_pct", cfg.max_slippage_pct_default))
        min_edge_retention = float(
            overrides.get("min_edge_retention", cfg.min_edge_retention_default)
        )
        if min_score_override is not None:
            min_score += min_score_override

        book_metrics = derive_best_bid_ask_mid_spread(state.orderbook)
        mid = book_metrics["mid_yes"]
        spread = book_metrics["spread_yes"]

        reasons: List[str] = []
        if mid is None or spread is None:
            reasons.append("DATA_STALE")
            liquidity_score = 0.0
            slippage_pct, slippage_bps = 0.0, 0.0
            edge_retention = 0.0
            gate_pass = False
            would_block = True
            return LiquidityGateResult(
                gate_pass=gate_pass,
                liquidity_score=liquidity_score,
                components={},
                slippage_bps=slippage_bps,
                slippage_pct=slippage_pct,
                edge_retention_estimate=edge_retention,
                reasons=reasons,
                would_block=would_block,
                size_adjustment_if_enabled=0.0,
            )

        depth_usd = compute_depth_band_usd(
            state.orderbook, side=intent.side, band_cents=cfg.depth_window_cents
        )
        normalized_depth = min(depth_usd / cfg.depth_scale_usd, 1.0)

        inverse_spread = 1.0 / (1.0 + (spread / cfg.spread_k))

        vol = self._mid_volatility(state, cfg.vol_lookback_sec)
        stability_factor = math.exp(-vol / cfg.vol_scale) if vol is not None else 1.0

        trade_intensity = self._trade_intensity(state, cfg.vol_lookback_sec)
        trade_intensity_factor = 0.5 * (
            1.0 - math.exp(-trade_intensity[0] / cfg.trade_count_scale)
        ) + 0.5 * (1.0 - math.exp(-trade_intensity[1] / cfg.trade_vol_scale))

        components = LiquidityComponents(
            normalized_depth=normalized_depth,
            inverse_spread=inverse_spread,
            stability_factor=stability_factor,
            trade_intensity_factor=trade_intensity_factor,
        )
        liquidity_score_raw = (
            components.normalized_depth
            * components.inverse_spread
            * components.stability_factor
            * components.trade_intensity_factor
        )

        multipliers = {}
        if storage and not regime_features:
            current_metrics = {
                "spread_yes_cents": spread,
                "depth_band_usd": depth_usd,
                "volatility_z": 0.0,
            }
            regime_features = get_regime_features(storage, state.market_ticker, current_metrics)

        if regime_features:
            adjusted_components, multipliers, regime_reasons = apply_regime_penalties(
                components.as_dict(), regime_features, cfg
            )
            components = LiquidityComponents(**adjusted_components)
            liquidity_score_raw = (
                components.normalized_depth
                * components.inverse_spread
                * components.stability_factor
                * components.trade_intensity_factor
            )
            reasons.extend(regime_reasons)

        liquidity_score = 100.0 * max(0.0, min(liquidity_score_raw, 1.0))

        slippage_pct, slippage_bps = simulate_slippage_pct(
            state.orderbook, intent.side, intent.target_notional_usd
        )

        edge_retention = 0.0
        if intent.edge_net_before_slippage > 0:
            edge_retention = max(
                0.0,
                (intent.edge_net_before_slippage - slippage_pct)
                / max(intent.edge_net_before_slippage, 1e-9),
            )

        if liquidity_score < min_score:
            reasons.append("LIQ_SCORE_LOW")
        if spread > cfg.depth_window_cents:
            reasons.append("SPREAD_TOO_WIDE")
        if slippage_pct > max_slippage:
            reasons.append("SLIPPAGE_TOO_HIGH")
        if edge_retention < min_edge_retention:
            reasons.append("EDGE_RETENTION_LOW")
        if normalized_depth < 0.1:
            reasons.append("DEPTH_TOO_THIN")

        gate_pass = not reasons
        would_block = not gate_pass

        size_adjustment = 1.0
        if slippage_pct > max_slippage and slippage_pct > 0:
            size_adjustment = max_slippage / slippage_pct
        if liquidity_score < min_score:
            size_adjustment = 0.0

        return LiquidityGateResult(
            gate_pass=gate_pass,
            liquidity_score=liquidity_score,
            components={**components.as_dict(), **multipliers},
            slippage_bps=slippage_bps,
            slippage_pct=slippage_pct,
            edge_retention_estimate=edge_retention,
            reasons=reasons,
            would_block=would_block,
            size_adjustment_if_enabled=size_adjustment,
        )

    def _mid_volatility(self, state: MarketState, lookback_sec: int) -> Optional[float]:
        now_ms = state.ts_ms
        window_start = now_ms - lookback_sec * 1000
        prices = [
            _to_yes_price(trade.side, trade.price_cents)
            for trade in state.recent_trades
            if trade.ts_ms >= window_start
        ]
        if len(prices) < 2:
            return None
        returns = np.diff(prices) / np.maximum(prices[:-1], 1e-9)
        return float(np.std(returns))

    def _trade_intensity(self, state: MarketState, lookback_sec: int) -> Tuple[float, float]:
        now_ms = state.ts_ms
        window_start = now_ms - lookback_sec * 1000
        trades = [trade for trade in state.recent_trades if trade.ts_ms >= window_start]
        if not trades:
            return 0.0, 0.0
        minutes = max(lookback_sec / 60.0, 1e-9)
        trade_count_per_min = len(trades) / minutes
        trade_vol_per_min = sum(trade.qty for trade in trades) / minutes
        return trade_count_per_min, trade_vol_per_min
