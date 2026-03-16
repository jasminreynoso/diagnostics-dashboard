"""Generate analytics reports for Kalshi market categories."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

from analytics.correlation_clustering import cluster_markets
from analytics.liquidity_metrics import compute_liquidity_metrics
from analytics.repricing_analysis import compute_repricing_metrics
from analytics.scoring import compute_liquidity_score
from analytics.slippage_simulation import simulate_slippage
from common.config import Config


def _parse_json_column(series: pd.Series) -> pd.Series:
    return series.apply(lambda value: json.loads(value) if isinstance(value, str) else value)


def _normalize_ladder(ladder: List[Dict[str, float]]) -> List[List[float]]:
    if not ladder:
        return []
    if isinstance(ladder[0], dict):
        return [[float(level["price"]), float(level["size"])] for level in ladder]
    return [[float(item[0]), float(item[1])] for item in ladder]


def _load_tables(db_path: str) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    conn = sqlite3.connect(db_path)
    markets = pd.read_sql("SELECT * FROM markets", conn)
    orderbooks = pd.read_sql("SELECT * FROM orderbooks", conn)
    trades = pd.read_sql("SELECT * FROM trades", conn)
    conn.close()

    if not markets.empty:
        markets["data_json"] = _parse_json_column(markets["data_json"])

    if not orderbooks.empty:
        orderbooks["bids_json"] = _parse_json_column(orderbooks["bids_json"])
        orderbooks["asks_json"] = _parse_json_column(orderbooks["asks_json"])
        orderbooks = orderbooks.rename(columns={"bids_json": "bids", "asks_json": "asks"})
        orderbooks["bids"] = orderbooks["bids"].apply(_normalize_ladder)
        orderbooks["asks"] = orderbooks["asks"].apply(_normalize_ladder)

    return markets, orderbooks, trades


def _extract_metadata(markets: pd.DataFrame) -> pd.DataFrame:
    if markets.empty:
        return pd.DataFrame(columns=["market_id", "category", "event_ticker", "strike"])

    rows = []
    for _, row in markets.iterrows():
        data = row.get("data_json", {}) or {}
        rows.append(
            {
                "market_id": row["market_id"],
                "category": data.get("category") or data.get("category_name") or "unknown",
                "event_ticker": data.get("event_ticker") or data.get("event") or None,
                "strike": data.get("strike") or data.get("strike_price") or None,
            }
        )
    return pd.DataFrame(rows).drop_duplicates(subset=["market_id"])


def _category_summary(
    liquidity: pd.DataFrame,
    repricing: pd.DataFrame,
    slippage: pd.DataFrame,
    scores: pd.DataFrame,
    metadata: pd.DataFrame,
) -> pd.DataFrame:
    if liquidity.empty:
        return pd.DataFrame()

    liquidity = liquidity.merge(metadata, on="market_id", how="left")
    scores = scores.merge(metadata, on="market_id", how="left")
    repricing = repricing.merge(metadata, on="market_id", how="left")
    slippage_50k = slippage[slippage["notional"] == 50_000].merge(
        metadata, on="market_id", how="left"
    )

    summary = (
        liquidity.groupby("category", as_index=False)
        .agg(
            avg_depth=("avg_depth_top3", "mean"),
            avg_spread=("avg_bid_ask_spread", "mean"),
            avg_spread_bps=("avg_bid_ask_spread_bps", "mean"),
        )
        .merge(
            repricing.groupby("category", as_index=False).agg(
                avg_reprice_time=("avg_reprice_time", "mean")
            ),
            on="category",
            how="left",
        )
        .merge(
            scores.groupby("category", as_index=False).agg(
                liquidity_score=("liquidity_score", "mean")
            ),
            on="category",
            how="left",
        )
        .merge(
            slippage_50k.groupby("category", as_index=False).agg(
                slippage_50k=("avg_slippage", "mean"),
                edge_retention_ratio=("edge_retention_ratio", "mean"),
            ),
            on="category",
            how="left",
        )
    )

    summary["strategy_readiness_score"] = _strategy_readiness(summary)
    return summary


def _strategy_readiness(summary: pd.DataFrame) -> pd.Series:
    reprice = summary["avg_reprice_time"].fillna(summary["avg_reprice_time"].median())
    inv_reprice = 1.0 / (reprice + 1e-6)
    inv_reprice_norm = (inv_reprice - inv_reprice.min()) / (
        inv_reprice.max() - inv_reprice.min() + 1e-9
    )
    liquidity_norm = summary["liquidity_score"].fillna(0) / 100.0
    edge_norm = summary["edge_retention_ratio"].fillna(0)

    score = 100.0 * (0.4 * liquidity_norm + 0.3 * inv_reprice_norm + 0.3 * edge_norm)
    return score.clip(0, 100)


def generate_report(
    db_path: str,
    category: Optional[str] = None,
    output_dir: str = "reports",
) -> Dict[str, object]:
    """Generate analytics report artifacts for a category or all data."""
    np.random.seed(42)
    os.makedirs(output_dir, exist_ok=True)

    markets, orderbooks, trades = _load_tables(db_path)
    metadata = _extract_metadata(markets)

    if category:
        category_ids = metadata[metadata["category"] == category]["market_id"].unique()
        orderbooks = orderbooks[orderbooks["market_id"].isin(category_ids)]
        trades = trades[trades["market_id"].isin(category_ids)]
        metadata = metadata[metadata["market_id"].isin(category_ids)]

    liquidity = compute_liquidity_metrics(orderbooks, trades)
    repricing_result = compute_repricing_metrics(trades)
    slippage = simulate_slippage(orderbooks)
    scores = compute_liquidity_score(liquidity)
    clusters, concentration = cluster_markets(trades, metadata)

    summary = _category_summary(
        liquidity,
        repricing_result.metrics,
        slippage,
        scores,
        metadata,
    )

    scope = category or "all"
    csv_path = os.path.join(output_dir, f"summary_{scope}.csv")
    summary.to_csv(csv_path, index=False)

    dashboard = {
        "scope": scope,
        "cluster_concentration": concentration,
        "cluster_assignments": clusters.to_dict(orient="records"),
        "repricing_histogram": repricing_result.histogram,
        "summary": summary.to_dict(orient="records"),
    }
    json_path = os.path.join(output_dir, f"dashboard_{scope}.json")
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(dashboard, handle, indent=2)

    printable = summary[[
        "category",
        "avg_depth",
        "avg_spread",
        "avg_reprice_time",
        "liquidity_score",
        "slippage_50k",
    ]].fillna(0.0)

    print(printable.to_string(index=False))

    return {
        "csv_path": csv_path,
        "json_path": json_path,
        "summary": summary,
    }


def main(argv: Optional[Iterable[str]] = None) -> None:
    """CLI entry point for analytics report generation."""
    parser = argparse.ArgumentParser(description="Kalshi analytics report generator")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--category", type=str, help="Generate report for a category")
    group.add_argument("--all", action="store_true", help="Generate report for all categories")
    args = parser.parse_args(list(argv) if argv is not None else None)

    config = Config.from_env()
    category = args.category if args.category else None
    generate_report(config.db_path, category=category)


if __name__ == "__main__":
    main()
