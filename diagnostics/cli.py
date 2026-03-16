"""CLI entrypoint for diagnostics workflows.

Shadow log format (JSONL) supports both precomputed metrics and raw snapshots:
- Precomputed: mid_yes_cents, spread_yes_cents, depth_top3_usd, depth_band_usd, trade_intensity
- Raw snapshot: orderbook_yes_bids, orderbook_no_bids, orderbook_ts_ms
  where bids are list[{"price_cents": int, "qty": int}]
"""

from __future__ import annotations

import argparse
import os
import time
from typing import Iterable, Optional

from diagnostics.config import DiagnosticsConfig
from diagnostics.context import DiagnosticsContext
from diagnostics.maintenance import build_baselines, ingest_metrics, vacuum
from diagnostics.reports import generate_reports
from diagnostics.storage import DiagnosticsStorage


def _build_context(db_path: Optional[str] = None) -> DiagnosticsContext:
    config = DiagnosticsConfig.from_env()
    db_path = db_path or os.getenv("DB_PATH", "./diagnostics.db")
    storage = DiagnosticsStorage(db_path)
    return DiagnosticsContext(storage=storage, config=config)


def main(argv: Optional[Iterable[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Diagnostics CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    run_once_cmd = sub.add_parser("run_once")
    run_once_cmd.add_argument("--shadow_log", default=os.getenv("SHADOW_LOG_PATH", "./shadow.jsonl"))
    run_once_cmd.add_argument("--db", default=os.getenv("DB_PATH", "./diagnostics.db"))
    run_once_cmd.add_argument("--out_dir", default="./reports")

    ingest_cmd = sub.add_parser("ingest")
    ingest_cmd.add_argument("--shadow_log", default=os.getenv("SHADOW_LOG_PATH", "./shadow.jsonl"))
    ingest_cmd.add_argument("--db", default=os.getenv("DB_PATH", "./diagnostics.db"))

    baseline_cmd = sub.add_parser("build_baselines")
    baseline_cmd.add_argument("--db", default=os.getenv("DB_PATH", "./diagnostics.db"))
    baseline_cmd.add_argument("--asof", default="now")

    report_cmd = sub.add_parser("report")
    report_cmd.add_argument("--shadow_log", default=os.getenv("SHADOW_LOG_PATH", "./shadow.jsonl"))
    report_cmd.add_argument("--out_dir", default="./reports")

    vacuum_cmd = sub.add_parser("vacuum")
    vacuum_cmd.add_argument("--db", default=os.getenv("DB_PATH", "./diagnostics.db"))

    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "ingest":
        ingest_metrics(args.db, args.shadow_log)
        return

    if args.command == "build_baselines":
        asof_ts_ms = int(time.time() * 1000) if args.asof == "now" else int(args.asof)
        build_baselines(args.db, asof_ts_ms)
        return

    if args.command == "report":
        generate_reports(args.shadow_log, args.out_dir)
        return

    if args.command == "vacuum":
        vacuum(args.db)
        return

    context = _build_context(args.db)
    ingest_metrics(args.db, args.shadow_log)
    build_baselines(args.db, int(time.time() * 1000))
    generate_reports(args.shadow_log, args.out_dir)


if __name__ == "__main__":
    main()
