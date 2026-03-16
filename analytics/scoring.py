"""Liquidity scoring for markets."""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_liquidity_score(metrics: pd.DataFrame) -> pd.DataFrame:
    """Compute a 0-100 liquidity score per market per day.

    Requires columns: market_id, date, avg_depth_top3, avg_bid_ask_spread, orderbook_stability
    """
    if metrics.empty:
        return pd.DataFrame()

    df = metrics.copy()
    depth = df["avg_depth_top3"].to_numpy()
    spread = df["avg_bid_ask_spread"].to_numpy()
    stability = df["orderbook_stability"].to_numpy()

    depth_norm = (depth - np.nanmin(depth)) / (np.nanmax(depth) - np.nanmin(depth) + 1e-9)
    spread_inv = 1.0 / (spread + 1e-6)
    spread_norm = (spread_inv - np.nanmin(spread_inv)) / (
        np.nanmax(spread_inv) - np.nanmin(spread_inv) + 1e-9
    )
    stability_factor = 1.0 / (1.0 + stability)
    stability_norm = (stability_factor - np.nanmin(stability_factor)) / (
        np.nanmax(stability_factor) - np.nanmin(stability_factor) + 1e-9
    )

    score = 100.0 * depth_norm * spread_norm * stability_norm
    df["liquidity_score"] = np.clip(score, 0.0, 100.0)
    return df
