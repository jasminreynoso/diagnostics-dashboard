"""Shadow mode logging for diagnostics decisions."""

from __future__ import annotations

import json
from typing import Any, Dict

from diagnostics.config import DiagnosticsConfig
from diagnostics.models import MarketState, StrategyIntent


def log_shadow(
    state: MarketState,
    intent: StrategyIntent,
    results: Dict[str, Any],
    config: DiagnosticsConfig,
) -> None:
    """Append a JSON line entry for shadow diagnostics."""
    liquidity = results["liquidity"]
    repricing = results["repricing"]
    cluster = results["cluster"]

    entry = {
        "event": "diagnostics",
        "ts_ms": state.ts_ms,
        "market_ticker": state.market_ticker,
        "category": state.category,
        "strategy_id": intent.strategy_id,
        "liquidity_score": liquidity.liquidity_score,
        "slippage_pct": liquidity.slippage_pct,
        "edge_retention_estimate": liquidity.edge_retention_estimate,
        "would_block": liquidity.would_block or (not repricing.gate_pass) or (not cluster.gate_pass),
        "block_reason": (liquidity.reasons + repricing.reasons + cluster.reasons),
        "size_adjustment_if_enabled": liquidity.size_adjustment_if_enabled,
        "regime_flags": [reason for reason in liquidity.reasons if reason.startswith("REGIME_")],
        "cluster_id": cluster.cluster_id,
        "cluster_exposure_frac": cluster.cluster_exposure_frac,
        "repricing_flags": repricing.reasons,
        "is_in_no_trade_window": repricing.is_in_no_trade_window,
        "window_type": repricing.window_type,
        "time_to_event_seconds": repricing.time_to_event_seconds,
        "target_notional_usd": intent.target_notional_usd,
    }

    with open(config.shadow_log_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")


def log_ingest_event(
    state: MarketState,
    metrics: Dict[str, float],
    inserted: int,
    config: DiagnosticsConfig,
) -> None:
    """Append a JSON line entry for orderbook ingestion events."""
    entry = {
        "event": "orderbook_ingested",
        "ts_ms": state.ts_ms,
        "market_ticker": state.market_ticker,
        "category": state.category,
        "mid_yes_cents": metrics.get("mid_yes_cents"),
        "spread_yes_cents": metrics.get("spread_yes_cents"),
        "depth_top3_usd": metrics.get("depth_top3_usd"),
        "depth_band_usd": metrics.get("depth_band_usd"),
        "trade_intensity": metrics.get("trade_intensity"),
        "inserted": inserted,
    }
    with open(config.shadow_log_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")
