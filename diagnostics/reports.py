"""Reporting utilities for diagnostics shadow logs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import pandas as pd


def _load_logs(path: str) -> pd.DataFrame:
    entries: List[Dict[str, object]] = []
    if not Path(path).exists():
        return pd.DataFrame()
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                entries.append(json.loads(line))
    return pd.DataFrame(entries)


def compute_deployable_capital(
    df: pd.DataFrame, retention_threshold: float = 0.70, agg: str = "median"
) -> float:
    """Return max notional where aggregated edge retention meets threshold."""
    if df.empty:
        return 0.0
    if agg == "p25":
        grouped = df.groupby("target_notional_usd", as_index=False).agg(
            edge_retention=("edge_retention_estimate", lambda x: float(x.quantile(0.25)))
        )
    else:
        grouped = df.groupby("target_notional_usd", as_index=False).agg(
            edge_retention=("edge_retention_estimate", agg)
        )
    eligible = grouped[grouped["edge_retention"] >= retention_threshold]
    if eligible.empty:
        return 0.0
    return float(eligible["target_notional_usd"].max())


def scaling_convexity(slip_50: float, slip_100: float, slip_25: float) -> float:
    """Compute convexity of slippage curve; higher is worse scaling."""
    return float((slip_100 - slip_50) - (slip_50 - slip_25))


def _regime_bucket(regime_flags: List[str]) -> str:
    flags = [flag for flag in regime_flags if flag.startswith("REGIME_")]
    if len(flags) >= 2:
        return "MULTI"
    if "REGIME_VOL_HIGH" in flags:
        return "VOL_SPIKE"
    if "REGIME_DEPTH_LOW" in flags:
        return "DEPTH_COLLAPSE"
    if "REGIME_SPREAD_WIDE" in flags:
        return "SPREAD_WIDENING"
    return "NORMAL"


def generate_reports(log_path: str = "./shadow.jsonl", output_dir: str = "./reports") -> str:
    """Generate CSV reports from shadow logs."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)

    logs = _load_logs(log_path)
    if logs.empty:
        return ""
    defaults = {
        "liquidity_score": 0.0,
        "slippage_pct": 0.0,
        "edge_retention_estimate": 0.0,
        "would_block": False,
        "target_notional_usd": 0.0,
        "cluster_exposure_frac": 0.0,
        "cluster_id": "unknown",
        "regime_flags": [],
        "category": "unknown",
        "is_in_no_trade_window": False,
        "market_ticker": "unknown",
    }
    for col, default in defaults.items():
        if col not in logs.columns:
            if isinstance(default, list):
                logs[col] = [default for _ in range(len(logs))]
            else:
                logs[col] = default

    category_summary = (
        logs.groupby("category", as_index=False)
        .agg(
            median_liquidity=("liquidity_score", "median"),
            median_slippage_50k=("slippage_pct", "median"),
            median_edge_retention=("edge_retention_estimate", "median"),
            pass_rate=("would_block", lambda x: 1.0 - x.mean()),
        )
    )
    category_summary.to_csv(output / "category_summary.csv", index=False)

    slippage_curve = (
        logs.groupby(["category", "target_notional_usd"], as_index=False)
        .agg(median_slippage=("slippage_pct", "median"))
    )
    slippage_curve.to_csv(output / "slippage_curves.csv", index=False)

    edge_retention_curve = (
        logs.groupby(["category", "target_notional_usd"], as_index=False)
        .agg(median_edge_retention=("edge_retention_estimate", "median"))
    )
    edge_retention_curve.to_csv(output / "edge_retention_by_size.csv", index=False)

    regime_flags = logs.explode("regime_flags")
    regime_penalty = (
        regime_flags.groupby("regime_flags", as_index=False)
        .size()
        .rename(columns={"size": "count"})
    )
    regime_penalty.to_csv(output / "regime_penalty_frequency.csv", index=False)

    cluster_summary = (
        logs.groupby("cluster_id", as_index=False)
        .agg(
            avg_exposure_frac=("cluster_exposure_frac", "mean"),
            max_exposure_frac=("cluster_exposure_frac", "max"),
            observations=("cluster_id", "count"),
        )
    )
    cluster_summary.to_csv(output / "cluster_exposure_summary.csv", index=False)

    logs["regime_bucket"] = logs["regime_flags"].apply(_regime_bucket)
    capacity_by_regime = (
        logs.groupby(["category", "regime_bucket", "target_notional_usd"], as_index=False)
        .agg(
            median_slippage=("slippage_pct", "median"),
            median_edge_retention=("edge_retention_estimate", "median"),
            obs_count=("target_notional_usd", "count"),
        )
    )
    deployable_rows = []
    for (category, bucket), subset in logs.groupby(["category", "regime_bucket"]):
        deployable_rows.append(
            {
                "category": category,
                "regime_bucket": bucket,
                "deployable_capital_70": compute_deployable_capital(subset, 0.70, "median"),
                "deployable_capital_60": compute_deployable_capital(subset, 0.60, "median"),
                "deployable_capital_p25": compute_deployable_capital(subset, 0.70, "p25"),
            }
        )
    deployable_df = pd.DataFrame(deployable_rows)
    capacity_by_regime = capacity_by_regime.merge(
        deployable_df, on=["category", "regime_bucket"], how="left"
    )
    capacity_by_regime.to_csv(output / "capacity_by_regime.csv", index=False)

    deployable_category = []
    for category, subset in logs.groupby("category"):
        deployable_category.append(
            {
                "category": category,
                "deployable_capital_70": compute_deployable_capital(subset, 0.70, "median"),
                "deployable_capital_60": compute_deployable_capital(subset, 0.60, "median"),
                "deployable_capital_p25": compute_deployable_capital(subset, 0.70, "p25"),
            }
        )
    pd.DataFrame(deployable_category).to_csv(
        output / "deployable_capital_by_category.csv", index=False
    )

    deployable_market = []
    for market, subset in logs.groupby("market_ticker"):
        deployable_market.append(
            {
                "market_ticker": market,
                "deployable_capital_70": compute_deployable_capital(subset, 0.70, "median"),
                "deployable_capital_60": compute_deployable_capital(subset, 0.60, "median"),
                "deployable_capital_p25": compute_deployable_capital(subset, 0.70, "p25"),
            }
        )
    pd.DataFrame(deployable_market).to_csv(
        output / "deployable_capital_by_market.csv", index=False
    )

    macro_stats = (
        logs.groupby("category", as_index=False)
        .agg(
            macro_window_pct=("is_in_no_trade_window", "mean"),
            macro_block_pct=("is_in_no_trade_window", "mean"),
        )
    )
    macro_stats.to_csv(output / "macro_window_block_stats.csv", index=False)

    convexity_rows = []
    for category, subset in logs.groupby("category"):
        slip_25 = _median_for_size(subset, category, 25_000, "slippage_pct")
        slip_50 = _median_for_size(subset, category, 50_000, "slippage_pct")
        slip_100 = _median_for_size(subset, category, 100_000, "slippage_pct")
        convexity_rows.append(
            {
                "category": category,
                "scaling_convexity": scaling_convexity(slip_50, slip_100, slip_25),
            }
        )
    pd.DataFrame(convexity_rows).to_csv(
        output / "scaling_convexity_by_category.csv", index=False
    )

    verdicts = _verdict_table(category_summary, logs)
    return verdicts


def _deployable_capital(category: str, logs: pd.DataFrame) -> float:
    subset = logs[logs["category"] == category]
    if subset.empty:
        return 0.0
    curve = (
        subset.groupby("target_notional_usd", as_index=False)
        .agg(median_edge_retention=("edge_retention_estimate", "median"))
        .sort_values("target_notional_usd")
    )
    eligible = curve[curve["median_edge_retention"] >= 0.70]
    if eligible.empty:
        return 0.0
    return float(eligible["target_notional_usd"].max())


def _median_for_size(subset: pd.DataFrame, category: str, size: float, field: str) -> float:
    subset = subset[(subset["category"] == category) & (subset["target_notional_usd"] == size)]
    if subset.empty:
        return 0.0
    return float(subset[field].median())


def _verdict_table(category_summary: pd.DataFrame, logs: pd.DataFrame) -> str:
    verdict_rows = []
    for _, row in category_summary.iterrows():
        category = row["category"]
        subset = logs[logs["category"] == category]
        if subset.empty:
            verdict = "FAIL"
        else:
            pass_rate = (
                (subset["liquidity_score"] >= 65)
                & (subset["edge_retention_estimate"] >= 0.70)
            ).mean()
            slippage_ok = _median_for_size(subset, category, 50_000, "slippage_pct") <= 0.005
            liquidity_ok = row["median_liquidity"] >= 65
            edge_ok = _median_for_size(subset, category, 50_000, "edge_retention_estimate") >= 0.70
            verdict = "PASS" if pass_rate >= 0.70 and slippage_ok and liquidity_ok and edge_ok else "FAIL"

        verdict_rows.append(
            {
                "Category": category,
                "Deployable Capital @70%": _deployable_capital(category, logs),
                "Deployable Capital Normal": compute_deployable_capital(
                    subset[subset["regime_bucket"] == "NORMAL"], 0.70, "median"
                ),
                "Deployable Capital Stress": compute_deployable_capital(
                    subset[subset["regime_bucket"] != "NORMAL"], 0.70, "median"
                ),
                "Median Liquidity": round(row["median_liquidity"], 2),
                "Slippage@50k": round(_median_for_size(subset, category, 50_000, "slippage_pct"), 4),
                "Slippage@100k": round(_median_for_size(subset, category, 100_000, "slippage_pct"), 4),
                "EdgeRet@50k": round(
                    _median_for_size(subset, category, 50_000, "edge_retention_estimate"), 4
                ),
                "Scaling Convexity": round(
                    scaling_convexity(
                        _median_for_size(subset, category, 50_000, "slippage_pct"),
                        _median_for_size(subset, category, 100_000, "slippage_pct"),
                        _median_for_size(subset, category, 25_000, "slippage_pct"),
                    ),
                    6,
                ),
                "Macro Window %": round(
                    float(subset["is_in_no_trade_window"].mean()) if not subset.empty else 0.0, 4
                ),
                "Macro Block %": round(
                    float(subset["is_in_no_trade_window"].mean()) if not subset.empty else 0.0, 4
                ),
                "Verdict": verdict,
            }
        )

    table = pd.DataFrame(verdict_rows)
    return table.to_string(index=False)
