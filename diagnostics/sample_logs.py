"""Sample shadow log generator for smoke testing diagnostics.

Usage:
  python -m diagnostics.sample_logs generate --out ./sample_shadow.jsonl --n_markets 20 --minutes 60 --seed 1337
"""

from __future__ import annotations

import argparse
import json
import random
import time
from typing import Iterable, List, Optional


def _random_bids(base_price: int, levels: int, qty_base: int) -> List[dict]:
    bids = []
    for i in range(levels):
        price = max(1, min(99, base_price - i))
        bids.append({"price_cents": price, "qty": qty_base + random.randint(0, qty_base)})
    return bids


def generate_logs(
    out_path: str, n_markets: int, minutes: int, seed: int
) -> None:
    random.seed(seed)
    categories = ["weather", "economic", "short_binary", "politics"]
    start_ts_ms = int(time.time() * 1000) - minutes * 60 * 1000
    with open(out_path, "w", encoding="utf-8") as handle:
        for m in range(n_markets):
            category = random.choice(categories)
            market_ticker = f"{category[:2].upper()}-{m:03d}"
            for minute in range(minutes):
                ts_ms = start_ts_ms + minute * 60 * 1000
                base_price = random.randint(40, 60)
                if random.random() < 0.05:
                    base_price = random.randint(20, 80)
                yes_bids = _random_bids(base_price, 3, 50)
                no_bids = _random_bids(100 - base_price, 3, 50)
                slippage = abs(random.gauss(0.002, 0.001))
                edge_ret = max(0.0, 0.8 - slippage * 10)
                liquidity_score = max(0.0, min(100.0, 80 - slippage * 10000))
                regime_flags = []
                if slippage > 0.004:
                    regime_flags.append("REGIME_SPREAD_WIDE")
                if random.random() < 0.03:
                    regime_flags.append("REGIME_VOL_HIGH")

                is_macro = random.random() < 0.02
                entry = {
                    "event": "diagnostics",
                    "ts_ms": ts_ms,
                    "market_ticker": market_ticker,
                    "category": category,
                    "strategy_id": f"strat-{m}",
                    "liquidity_score": liquidity_score,
                    "slippage_pct": slippage,
                    "edge_retention_estimate": edge_ret,
                    "would_block": edge_ret < 0.70,
                    "block_reason": [],
                    "size_adjustment_if_enabled": 1.0,
                    "regime_flags": regime_flags,
                    "cluster_id": f"{category}:default",
                    "cluster_exposure_frac": random.random() * 0.3,
                    "repricing_flags": [],
                    "is_in_no_trade_window": is_macro,
                    "window_type": "macro" if is_macro else None,
                    "time_to_event_seconds": 30 if is_macro else None,
                    "target_notional_usd": random.choice([25_000, 50_000, 100_000]),
                    "orderbook_yes_bids": yes_bids,
                    "orderbook_no_bids": no_bids,
                    "orderbook_ts_ms": ts_ms,
                }
                handle.write(json.dumps(entry) + "\n")


def main(argv: Optional[Iterable[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Generate sample shadow logs")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--out", required=True)
    gen.add_argument("--n_markets", type=int, default=20)
    gen.add_argument("--minutes", type=int, default=60)
    gen.add_argument("--seed", type=int, default=1337)

    args = parser.parse_args(list(argv) if argv is not None else None)
    generate_logs(args.out, args.n_markets, args.minutes, args.seed)


if __name__ == "__main__":
    main()
