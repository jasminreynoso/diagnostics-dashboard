"""Diff helpers for diagnostics dashboard."""

from __future__ import annotations

from typing import Dict, List, Tuple

import pandas as pd


def _merge_by_category(current: pd.DataFrame, previous: pd.DataFrame, columns: List[str]) -> pd.DataFrame:
    current = current[["category", *columns]].rename(
        columns={col: f"{col}_current" for col in columns}
    )
    previous = previous[["category", *columns]].rename(
        columns={col: f"{col}_previous" for col in columns}
    )
    return current.merge(previous, on="category", how="outer")


def compute_drift_report(
    current: pd.DataFrame,
    previous: pd.DataFrame,
) -> pd.DataFrame:
    """Compute drift deltas between report runs."""
    cols = [
        "deployable_capital_70",
        "deployable_capital_normal",
        "deployable_capital_stress",
        "retention_50k",
        "liquidity_median",
        "stress_time_share",
        "top_cluster_concentration",
    ]
    merged = _merge_by_category(current, previous, cols)
    for col in cols:
        merged[f"{col}_delta"] = merged[f"{col}_current"] - merged[f"{col}_previous"]
        merged[f"{col}_pct_change"] = (
            merged[f"{col}_delta"] / merged[f"{col}_previous"].replace(0, pd.NA)
        )
    merged["flag_deployable_drop_20pct"] = merged["deployable_capital_70_pct_change"] <= -0.20
    merged["flag_retention_drop_10pct"] = merged["retention_50k_pct_change"] <= -0.10
    merged["flag_stress_time_up_15pct"] = merged["stress_time_share_pct_change"] >= 0.15
    return merged
