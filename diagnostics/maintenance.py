"""Maintenance jobs for diagnostics metrics and baselines."""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from typing import Dict, Iterable, List, Optional

from diagnostics.baselines import BaselineBuilder
from diagnostics.config import DiagnosticsConfig
from diagnostics.models import OrderBookSnapshot
from diagnostics.orderbook_math import (
    compute_depth_band_usd,
    compute_depth_top3_usd,
    derive_best_bid_ask_mid_spread,
)
from diagnostics.storage import DiagnosticsStorage


def _trade_intensity_from_trades(trades: List[Dict[str, object]], now_ts_ms: int, lookback_sec: int) -> float:
    if not trades:
        return 0.0
    window_start = now_ts_ms - lookback_sec * 1000
    count = sum(1 for trade in trades if trade.get("ts_ms", 0) >= window_start)
    minutes = max(lookback_sec / 60.0, 1e-9)
    return count / minutes


def ingest_metrics(db_path: str, shadow_log_path: str) -> int:
    """Ingest shadow logs into orderbook_metrics table."""
    storage = DiagnosticsStorage(db_path)
    cfg = DiagnosticsConfig.from_env()
    rows: List[Dict[str, object]] = []
    with open(shadow_log_path, "r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            entry = json.loads(line)
            raw_yes = entry.get("orderbook_yes_bids")
            raw_no = entry.get("orderbook_no_bids")
            raw_ts = entry.get("orderbook_ts_ms")
            used_raw = raw_yes is not None and raw_no is not None and raw_ts is not None

            if used_raw:
                snapshot = OrderBookSnapshot(
                    ts_ms=raw_ts,
                    yes_bids=raw_yes,
                    no_bids=raw_no,
                )
                metrics = derive_best_bid_ask_mid_spread(snapshot)
                mid_yes = metrics["mid_yes"]
                spread_yes = metrics["spread_yes"]
                depth_top3 = compute_depth_top3_usd(snapshot, side="YES")
                depth_band = compute_depth_band_usd(
                    snapshot, side="YES", band_cents=cfg.depth_window_cents
                )
                trades = entry.get("recent_trades", [])
                trade_intensity = None
                if trades:
                    trade_intensity = _trade_intensity_from_trades(
                        trades, raw_ts, cfg.vol_lookback_sec
                    )
                if any(
                    entry.get(key) is not None
                    for key in [
                        "mid_yes_cents",
                        "spread_yes_cents",
                        "depth_band_usd",
                        "depth_top3_usd",
                        "trade_intensity",
                    ]
                ):
                    print("METRICS_OVERRIDDEN_BY_RAW_SNAPSHOT")
                row = {
                    "market_ticker": entry["market_ticker"],
                    "category": entry["category"],
                    "ts_ms": raw_ts,
                    "mid_yes_cents": mid_yes,
                    "spread_yes_cents": spread_yes,
                    "depth_band_usd": depth_band,
                    "depth_top3_usd": depth_top3,
                    "trade_intensity": trade_intensity,
                }
            else:
                row = {
                    "market_ticker": entry["market_ticker"],
                    "category": entry["category"],
                    "ts_ms": entry["ts_ms"],
                    "mid_yes_cents": entry.get("mid_yes_cents"),
                    "spread_yes_cents": entry.get("spread_yes_cents"),
                    "depth_band_usd": entry.get("depth_band_usd"),
                    "depth_top3_usd": entry.get("depth_top3_usd"),
                    "trade_intensity": entry.get("trade_intensity"),
                }
            rows.append(row)
    return storage.insert_orderbook_metrics(rows)


def build_baselines(db_path: str, asof_ts_ms: int) -> int:
    """Build baselines for all markets seen in the window."""
    storage = DiagnosticsStorage(db_path)
    cursor = storage.conn.execute(
        "SELECT DISTINCT market_ticker FROM orderbook_metrics "
        "WHERE ts_ms >= ?",
        (asof_ts_ms - 7 * 24 * 60 * 60 * 1000,),
    )
    tickers = [row[0] for row in cursor.fetchall()]
    builder = BaselineBuilder()
    builder.build_many_baselines(storage, tickers, asof_ts_ms)
    return len(tickers)


def vacuum(db_path: str) -> None:
    """Run VACUUM and ANALYZE."""
    conn = sqlite3.connect(db_path)
    conn.execute("VACUUM")
    conn.execute("ANALYZE")
    conn.commit()
    conn.close()


def main(argv: Optional[Iterable[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Diagnostics maintenance jobs")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest_cmd = sub.add_parser("ingest_metrics")
    ingest_cmd.add_argument("--db", default="./diagnostics.db")
    ingest_cmd.add_argument("--shadow_log", required=True)

    baseline_cmd = sub.add_parser("build_baselines")
    baseline_cmd.add_argument("--db", default="./diagnostics.db")
    baseline_cmd.add_argument("--asof", default="now")

    vacuum_cmd = sub.add_parser("vacuum")
    vacuum_cmd.add_argument("--db", default="./diagnostics.db")

    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "ingest_metrics":
        ingest_metrics(args.db, args.shadow_log)
    elif args.command == "build_baselines":
        asof_ts_ms = int(time.time() * 1000) if args.asof == "now" else int(args.asof)
        build_baselines(args.db, asof_ts_ms)
    else:
        vacuum(args.db)


if __name__ == "__main__":
    main()
