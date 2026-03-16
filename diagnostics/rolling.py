"""Rolling feature computation and volatility z-score."""

from __future__ import annotations

import math
from typing import Dict, Optional

import numpy as np

from diagnostics.config import DiagnosticsConfig
from diagnostics.orderbook_math import (
    compute_depth_band_usd,
    compute_depth_top3_usd,
    derive_best_bid_ask_mid_spread,
)
from diagnostics.models import MarketState, OrderBookLevel
from diagnostics.storage import DiagnosticsStorage


class RollingFeatureComputer:
    """Compute rolling metrics and update EWMA volatility cache."""

    def __init__(self, config: Optional[DiagnosticsConfig] = None) -> None:
        self.config = config or DiagnosticsConfig.from_env()

    def compute_metrics(self, state: MarketState) -> Dict[str, float]:
        """Compute current metrics from a MarketState.

        Returns values in cents for prices and USD for depth.
        """
        orderbook = state.orderbook
        metrics = derive_best_bid_ask_mid_spread(orderbook)
        mid = metrics["mid_yes"]
        spread = metrics["spread_yes"]

        if mid is None or spread is None:
            return {
                "mid_yes_cents": 0.0,
                "spread_yes_cents": 0.0,
                "depth_top3_usd": 0.0,
                "depth_band_usd": 0.0,
                "trade_intensity": 0.0,
            }

        depth_top3_usd = compute_depth_top3_usd(orderbook, side="YES")
        depth_band_usd = compute_depth_band_usd(
            orderbook, side="YES", band_cents=self.config.depth_window_cents
        )

        trade_intensity = self._trade_intensity(state)

        return {
            "mid_yes_cents": float(mid),
            "spread_yes_cents": float(spread),
            "depth_top3_usd": float(depth_top3_usd),
            "depth_band_usd": float(depth_band_usd),
            "trade_intensity": float(trade_intensity),
        }

    def update_cache_and_get_vol_z(
        self,
        storage: DiagnosticsStorage,
        market_ticker: str,
        ts_ms: int,
        mid_cents: float,
        baseline_mean: float,
        baseline_std: float,
    ) -> float:
        """Update EWMA variance cache and compute volatility z-score."""
        cache = storage.get_feature_cache(market_ticker) or {}
        last_mid = cache.get("last_mid")
        ewma_var = cache.get("ewma_var", 0.0)

        if last_mid and last_mid > 0 and mid_cents > 0:
            r_t = math.log(mid_cents / last_mid)
        else:
            r_t = 0.0

        lam = self.config.ewma_lambda
        ewma_var = lam * ewma_var + (1.0 - lam) * (r_t ** 2)
        vol_30s = math.sqrt(ewma_var)

        storage.update_feature_cache(
            market_ticker,
            {
                "last_ts_ms": ts_ms,
                "ewma_mid": mid_cents,
                "ewma_var": ewma_var,
                "last_mid": mid_cents,
            },
        )

        denom = max(baseline_std, 1e-9)
        return float((vol_30s - baseline_mean) / denom)

    def _trade_intensity(self, state: MarketState) -> float:
        lookback_sec = self.config.vol_lookback_sec
        window_start = state.ts_ms - lookback_sec * 1000
        trades = [trade for trade in state.recent_trades if trade.ts_ms >= window_start]
        if not trades:
            return 0.0
        minutes = max(lookback_sec / 60.0, 1e-9)
        return len(trades) / minutes
