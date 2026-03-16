"""Repricing speed analytics for trade-based price moves."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class RepricingResult:
    """Container for repricing metrics and histogram data."""

    metrics: pd.DataFrame
    histogram: Dict[str, List[float]]


def _compute_reprice_time(trades: pd.DataFrame) -> List[float]:
    """Compute repricing times in seconds for a market's trades."""
    if trades.shape[0] < 3:
        return []

    trades = trades.sort_values("ts")
    prices = trades["price"].to_numpy()
    times = trades["ts"].astype("int64") // 1_000_000_000

    reprices: List[float] = []
    i = 1
    while i < len(prices):
        prev_price = prices[i - 1]
        if prev_price == 0:
            i += 1
            continue
        change = abs(prices[i] - prev_price) / prev_price
        if change < 0.01:
            i += 1
            continue

        start_ts = times[i]
        stabilized = None
        j = i
        while j < len(prices):
            window_start = times[j]
            window_end = window_start + 60
            mask = (times >= window_start) & (times <= window_end)
            if not mask.any():
                j += 1
                continue
            window_prices = prices[mask]
            base = window_prices[0]
            if base == 0:
                j += 1
                continue
            window_change = np.max(np.abs(window_prices - base) / base)
            if window_change <= 0.002:
                stabilized = window_start
                break
            j += 1

        if stabilized is not None:
            reprices.append(float(stabilized - start_ts))
            i = j + 1
        else:
            i += 1

    return reprices


def compute_repricing_metrics(trades: pd.DataFrame) -> RepricingResult:
    """Compute repricing speed metrics per market.

    trades expects columns: market_id, ts, price
    """
    if trades.empty:
        return RepricingResult(metrics=pd.DataFrame(), histogram={"bins": [], "counts": []})

    trades = trades.copy()
    trades["ts"] = pd.to_datetime(trades["ts"], utc=True)
    metrics_rows = []
    all_times: List[float] = []

    for market_id, group in trades.groupby("market_id"):
        times = _compute_reprice_time(group)
        all_times.extend(times)
        if not times:
            metrics_rows.append(
                {
                    "market_id": market_id,
                    "avg_reprice_time": np.nan,
                    "median_reprice_time": np.nan,
                }
            )
        else:
            metrics_rows.append(
                {
                    "market_id": market_id,
                    "avg_reprice_time": float(np.mean(times)),
                    "median_reprice_time": float(np.median(times)),
                }
            )

    if all_times:
        counts, bins = np.histogram(all_times, bins=10)
        histogram = {"bins": bins.tolist(), "counts": counts.tolist()}
    else:
        histogram = {"bins": [], "counts": []}

    return RepricingResult(metrics=pd.DataFrame(metrics_rows), histogram=histogram)
