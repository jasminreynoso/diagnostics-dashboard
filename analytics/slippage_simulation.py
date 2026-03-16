"""Slippage simulation using historical order book ladders."""

from __future__ import annotations

from typing import Dict, Iterable, List

import numpy as np
import pandas as pd


def _fill_price_from_ladder(ladder: List[List[float]], notional: float) -> float:
    """Compute volume-weighted fill price from a ladder for a buy order."""
    remaining = notional
    cost = 0.0
    filled = 0.0
    for price, size in ladder:
        level_notional = float(price) * float(size)
        if level_notional <= 0:
            continue
        take = min(remaining, level_notional)
        cost += take
        filled += take / float(price)
        remaining -= take
        if remaining <= 1e-9:
            break
    if filled <= 0:
        return float("nan")
    return cost / filled


def simulate_slippage(
    orderbooks: pd.DataFrame,
    notionals: Iterable[float] = (10_000, 25_000, 50_000, 100_000),
    tick_size: float = 0.01,
) -> pd.DataFrame:
    """Simulate slippage for market buy orders against historical ladders.

    orderbooks expects columns: market_id, best_bid, best_ask, asks
    """
    if orderbooks.empty:
        return pd.DataFrame()

    orderbooks = orderbooks.copy()
    orderbooks["mid"] = (orderbooks["best_bid"] + orderbooks["best_ask"]) / 2.0

    rows: List[Dict[str, float]] = []
    for market_id, group in orderbooks.groupby("market_id"):
        for notional in notionals:
            fill_prices = []
            mid_prices = []
            for _, row in group.iterrows():
                ladder = row["asks"] or []
                mid = row["mid"]
                if not ladder or pd.isna(mid):
                    continue
                fill_prices.append(_fill_price_from_ladder(ladder, float(notional)))
                mid_prices.append(float(mid))

            if not fill_prices:
                continue

            fill_prices = np.array(fill_prices, dtype=float)
            mid_prices = np.array(mid_prices, dtype=float)
            slippage = (fill_prices - mid_prices) / mid_prices

            stressed_1 = (fill_prices + tick_size - mid_prices) / mid_prices
            stressed_2 = (fill_prices + 2 * tick_size - mid_prices) / mid_prices
            edge_retention = 1.0 - np.nanmean(slippage)
            edge_retention_stress = 1.0 - np.nanmean(stressed_1)
            edge_retention_stress2 = 1.0 - np.nanmean(stressed_2)

            rows.append(
                {
                    "market_id": market_id,
                    "notional": float(notional),
                    "avg_fill_price": float(np.nanmean(fill_prices)),
                    "avg_mid_price": float(np.nanmean(mid_prices)),
                    "avg_slippage": float(np.nanmean(slippage)),
                    "edge_retention_ratio": float(edge_retention),
                    "edge_retention_ratio_stress1": float(edge_retention_stress),
                    "edge_retention_ratio_stress2": float(edge_retention_stress2),
                }
            )

    return pd.DataFrame(rows)
