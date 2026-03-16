"""Baseline builder for regime metrics."""

from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np

from diagnostics.storage import DiagnosticsStorage


class BaselineBuilder:
    """Compute rolling baselines from orderbook metrics."""

    def __init__(self, min_samples: int = 1000) -> None:
        self.min_samples = min_samples

    def build_market_baseline(
        self,
        storage: DiagnosticsStorage,
        market_ticker: str,
        end_ts_ms: int,
        lookback_days: int = 7,
    ) -> Dict[str, float]:
        """Build baseline stats for a market."""
        start_ts_ms = end_ts_ms - lookback_days * 24 * 60 * 60 * 1000
        metrics = storage.get_orderbook_metrics(market_ticker, start_ts_ms, end_ts_ms)
        sample_count = int(metrics.shape[0])

        if metrics.empty:
            baseline = {
                "market_ticker": market_ticker,
                "asof_ts_ms": end_ts_ms,
                "spread_p50": None,
                "spread_p80": None,
                "spread_p95": None,
                "depth_p20": None,
                "depth_p50": None,
                "depth_p80": None,
                "depth_p95": None,
                "vol_30s_mean": None,
                "vol_30s_std": None,
                "sample_count": 0,
            }
            storage.upsert_regime_baseline(baseline)
            return baseline

        spread = metrics["spread_yes_cents"].dropna().to_numpy()
        depth = metrics["depth_band_usd"].dropna().to_numpy()
        vol = metrics["trade_intensity"].dropna().to_numpy()

        baseline = {
            "market_ticker": market_ticker,
            "asof_ts_ms": end_ts_ms,
            "spread_p50": float(np.percentile(spread, 50)) if spread.size else None,
            "spread_p80": float(np.percentile(spread, 80)) if spread.size else None,
            "spread_p95": float(np.percentile(spread, 95)) if spread.size else None,
            "depth_p20": float(np.percentile(depth, 20)) if depth.size else None,
            "depth_p50": float(np.percentile(depth, 50)) if depth.size else None,
            "depth_p80": float(np.percentile(depth, 80)) if depth.size else None,
            "depth_p95": float(np.percentile(depth, 95)) if depth.size else None,
            "vol_30s_mean": float(np.mean(vol)) if vol.size else None,
            "vol_30s_std": float(np.std(vol)) if vol.size else None,
            "sample_count": sample_count,
        }

        if sample_count < self.min_samples:
            baseline["baseline_sample_low"] = True
            baseline["depth_p20"] = baseline["depth_p20"] or 0.0
            baseline["spread_p95"] = baseline["spread_p95"] or 0.0

        storage.upsert_regime_baseline(baseline)
        return baseline

    def build_many_baselines(
        self,
        storage: DiagnosticsStorage,
        market_tickers: List[str],
        end_ts_ms: int,
        lookback_days: int = 7,
    ) -> Dict[str, Dict[str, float]]:
        """Build baselines for multiple markets."""
        results: Dict[str, Dict[str, float]] = {}
        for ticker in market_tickers:
            results[ticker] = self.build_market_baseline(
                storage, ticker, end_ts_ms, lookback_days
            )
        return results
