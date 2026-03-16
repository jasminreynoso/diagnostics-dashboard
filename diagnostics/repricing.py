"""Repricing window analysis for macro event gating."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np

from diagnostics.config import DiagnosticsConfig
from diagnostics.models import RepricingGateResult


@dataclass(frozen=True)
class ScheduledEvent:
    """Scheduled macro event information."""

    name: str
    ts_ms: int
    event_type: str


def _find_stabilization_times(
    mid_series: List[Tuple[int, float]],
    config: DiagnosticsConfig,
) -> List[float]:
    if len(mid_series) < 3:
        return []

    series = sorted(mid_series, key=lambda item: item[0])
    times = np.array([item[0] for item in series], dtype=float)
    prices = np.array([item[1] for item in series], dtype=float)

    shock_threshold = config.reprice_shock_move_pct
    band = config.stabilization_band_pct
    hold_ms = config.stabilization_hold_sec * 1000

    stabilization_times: List[float] = []
    for idx in range(1, len(prices)):
        prev = prices[idx - 1]
        if prev <= 0:
            continue
        change = abs(prices[idx] - prev) / prev
        if change < shock_threshold:
            continue

        shock_time = times[idx]
        for j in range(idx, len(prices)):
            window_start = times[j]
            window_end = window_start + hold_ms
            mask = (times >= window_start) & (times <= window_end)
            if not mask.any():
                continue
            window_prices = prices[mask]
            base = window_prices[0]
            if base <= 0:
                continue
            window_change = np.max(np.abs(window_prices - base) / base)
            if window_change <= band:
                stabilization_times.append((window_start - shock_time) / 1000.0)
                break
    return stabilization_times


def seconds_to_stabilization(
    mid_series: List[Tuple[int, float]], config: Optional[DiagnosticsConfig] = None
) -> Optional[float]:
    """Return the first stabilization time after a shock move."""
    cfg = config or DiagnosticsConfig.from_env()
    times = _find_stabilization_times(mid_series, cfg)
    if not times:
        return None
    return float(times[0])


def summarize_stabilization(
    mid_series: List[Tuple[int, float]], config: Optional[DiagnosticsConfig] = None
) -> dict:
    """Return median and p75 stabilization seconds."""
    cfg = config or DiagnosticsConfig.from_env()
    times = _find_stabilization_times(mid_series, cfg)
    if not times:
        return {"median": None, "p75": None}
    return {
        "median": float(np.median(times)),
        "p75": float(np.percentile(times, 75)),
    }


def is_in_no_trade_window(
    now_ts_ms: int,
    scheduled_events: List[ScheduledEvent],
    window_sec: int,
) -> Tuple[bool, Optional[int]]:
    for event in scheduled_events:
        delta = abs(event.ts_ms - now_ts_ms) / 1000.0
        if delta <= window_sec:
            return True, int(delta)
    return False, None


class RepricingWindowAnalyzer:
    """Analyze repricing dynamics and macro no-trade windows."""

    def __init__(self, config: Optional[DiagnosticsConfig] = None) -> None:
        self.config = config or DiagnosticsConfig.from_env()

    def analyze(
        self,
        mid_series: List[Tuple[int, float]],
        now_ts_ms: int,
        scheduled_events: List[ScheduledEvent],
    ) -> RepricingGateResult:
        cfg = self.config
        stabilization_summary = summarize_stabilization(mid_series, cfg)
        median = stabilization_summary["median"]
        p75 = stabilization_summary["p75"]
        in_window, time_to_event = is_in_no_trade_window(
            now_ts_ms, scheduled_events, cfg.macro_no_trade_window_sec
        )

        reasons: List[str] = []
        if in_window:
            reasons.append("IN_MACRO_NO_TRADE_WINDOW")
        if median is not None and median > 45:
            reasons.append("STABILIZATION_SLOW")

        gate_pass = not in_window

        return RepricingGateResult(
            gate_pass=gate_pass,
            is_in_no_trade_window=in_window,
            window_type="macro" if in_window else None,
            time_to_event_seconds=time_to_event,
            median_stabilization_s=median,
            p75_stabilization_s=p75,
            reasons=reasons,
        )
