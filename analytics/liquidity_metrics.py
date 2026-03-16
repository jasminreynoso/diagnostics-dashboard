"""Liquidity metrics computed from order book and trade history."""

from __future__ import annotations

from typing import Tuple

import numpy as np
import pandas as pd


def _extract_depth_top3(orderbooks: pd.DataFrame) -> pd.Series:
    """Compute top-3 depth notional per snapshot from JSON ladder columns."""
    def _depth(row: pd.Series) -> float:
        bids = row["bids"] or []
        asks = row["asks"] or []
        top_bids = bids[:3]
        top_asks = asks[:3]
        notional = 0.0
        for price, size in top_bids + top_asks:
            notional += float(price) * float(size)
        return notional

    return orderbooks.apply(_depth, axis=1)


def compute_liquidity_metrics(
    orderbooks: pd.DataFrame, trades: pd.DataFrame
) -> pd.DataFrame:
    """Compute daily liquidity metrics per market.

    orderbooks expects columns: market_id, snapshot_ts, best_bid, best_ask, bids, asks
    trades expects columns: market_id, ts
    """
    if orderbooks.empty:
        return pd.DataFrame()

    orderbooks = orderbooks.copy()
    orderbooks["snapshot_ts"] = pd.to_datetime(orderbooks["snapshot_ts"], utc=True)
    orderbooks["date"] = orderbooks["snapshot_ts"].dt.date
    orderbooks["spread"] = orderbooks["best_ask"] - orderbooks["best_bid"]
    orderbooks["mid"] = (orderbooks["best_ask"] + orderbooks["best_bid"]) / 2.0
    orderbooks["spread_bps"] = np.where(
        orderbooks["mid"].notna() & (orderbooks["mid"] != 0),
        (orderbooks["spread"] / orderbooks["mid"]) * 10000.0,
        np.nan,
    )
    orderbooks["depth_top3"] = _extract_depth_top3(orderbooks)

    orderbooks["spread_change"] = orderbooks.groupby("market_id")["spread"].diff()

    daily_orderbook = (
        orderbooks.groupby(["market_id", "date"], as_index=False)
        .agg(
            avg_depth_top3=("depth_top3", "mean"),
            avg_bid_ask_spread=("spread", "mean"),
            avg_bid_ask_spread_bps=("spread_bps", "mean"),
            spread_volatility=("spread_change", "std"),
            orderbook_stability=("spread", "std"),
        )
        .fillna(0.0)
    )

    if trades.empty:
        daily_orderbook["trade_intensity"] = 0.0
        return daily_orderbook

    trades = trades.copy()
    trades["ts"] = pd.to_datetime(trades["ts"], utc=True)
    trades["date"] = trades["ts"].dt.date
    trades["minute"] = trades["ts"].dt.floor("min")

    trades_per_minute = (
        trades.groupby(["market_id", "date", "minute"], as_index=False)
        .size()
        .rename(columns={"size": "trades_in_minute"})
    )
    trade_intensity = (
        trades_per_minute.groupby(["market_id", "date"], as_index=False)
        .agg(trade_intensity=("trades_in_minute", "mean"))
    )

    return daily_orderbook.merge(trade_intensity, on=["market_id", "date"], how="left").fillna(
        {"trade_intensity": 0.0}
    )
