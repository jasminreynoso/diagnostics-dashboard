"""Correlation-based hierarchical clustering for markets."""

from __future__ import annotations

from typing import Dict, Tuple

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform


def _build_price_matrix(trades: pd.DataFrame) -> pd.DataFrame:
    trades = trades.copy()
    trades["ts"] = pd.to_datetime(trades["ts"], utc=True)
    trades["minute"] = trades["ts"].dt.floor("min")
    pivot = (
        trades.sort_values("ts")
        .groupby(["minute", "market_id"], as_index=False)
        .last()
        .pivot(index="minute", columns="market_id", values="price")
        .sort_index()
    )
    return pivot.ffill()


def _apply_metadata_distance(
    dist: pd.DataFrame, metadata: pd.DataFrame
) -> pd.DataFrame:
    meta = metadata.set_index("market_id")
    for i in dist.index:
        for j in dist.columns:
            if i == j:
                dist.loc[i, j] = 0.0
                continue
            base = dist.loc[i, j]
            if i in meta.index and j in meta.index:
                cat_i = meta.at[i, "category"]
                cat_j = meta.at[j, "category"]
                if cat_i and cat_j:
                    base = base * (0.9 if cat_i == cat_j else 1.1)

                ev_i = meta.at[i, "event_ticker"]
                ev_j = meta.at[j, "event_ticker"]
                strike_i = meta.at[i, "strike"]
                strike_j = meta.at[j, "strike"]
                if (
                    ev_i
                    and ev_j
                    and ev_i == ev_j
                    and strike_i is not None
                    and strike_j is not None
                    and abs(float(strike_i) - float(strike_j)) <= 1.0
                ):
                    base = max(base - 0.05, 0.0)
            dist.loc[i, j] = base
    return dist


def cluster_markets(
    trades: pd.DataFrame,
    metadata: pd.DataFrame,
    distance_threshold: float = 0.7,
    random_state: int = 42,
) -> Tuple[pd.DataFrame, float]:
    """Cluster markets using correlation and metadata distance adjustments.

    trades expects columns: market_id, ts, price
    metadata expects columns: market_id, category, event_ticker, strike
    """
    np.random.seed(random_state)
    if trades.empty:
        return pd.DataFrame(), 0.0

    matrix = _build_price_matrix(trades)
    matrix = matrix.dropna(axis=1, how="all")
    if matrix.shape[1] < 2:
        return pd.DataFrame(), 0.0

    corr = matrix.corr().fillna(0.0)
    dist = 1.0 - corr
    dist = _apply_metadata_distance(dist, metadata)

    condensed = squareform(dist.to_numpy(), checks=False)
    linkage_matrix = linkage(condensed, method="average")
    cluster_ids = fcluster(linkage_matrix, t=distance_threshold, criterion="distance")

    result = pd.DataFrame({"market_id": dist.index, "cluster_id": cluster_ids})
    total = len(cluster_ids)
    counts = result["cluster_id"].value_counts().to_numpy()
    hhi = float(np.sum((counts / total) ** 2)) if total > 0 else 0.0
    return result, hhi
