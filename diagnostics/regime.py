"""Regime detection and penalty application."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from diagnostics.config import DiagnosticsConfig
from diagnostics.storage import DiagnosticsStorage


@dataclass(frozen=True)
class RegimeState:
    """Current regime features."""

    volatility_z: float
    depth_percentile: float
    spread_percentile: float


def _percentile(value: float, p50: float, p80: float, p95: float) -> float:
    if p50 is None or p80 is None or p95 is None:
        return 1.0
    if value <= p50:
        return 0.5
    if value <= p80:
        return 0.8
    if value <= p95:
        return 0.95
    return 0.99


def _depth_percentile(value: float, p20: float, p50: float, p80: float, p95: float) -> float:
    if p20 is None or p50 is None or p80 is None or p95 is None:
        return 0.0
    if value <= p20:
        return 0.2
    if value <= p50:
        return 0.5
    if value <= p80:
        return 0.8
    if value <= p95:
        return 0.95
    return 0.99


def get_regime_features(
    storage: DiagnosticsStorage,
    market_ticker: str,
    current_metrics: Dict[str, float],
) -> Dict[str, float]:
    """Fetch baseline and compute regime features with conservative defaults."""
    baseline = storage.get_latest_baseline(market_ticker) if storage else None
    if not baseline:
        return {
            "depth_percentile": 0.10,
            "spread_percentile": 0.90,
            "volatility_z": 2.5,
            "baseline_missing": 1.0,
        }

    spread_pct = _percentile(
        current_metrics.get("spread_yes_cents", 0.0),
        baseline.get("spread_p50"),
        baseline.get("spread_p80"),
        baseline.get("spread_p95"),
    )
    depth_pct = _depth_percentile(
        current_metrics.get("depth_band_usd", 0.0),
        baseline.get("depth_p20"),
        baseline.get("depth_p50"),
        baseline.get("depth_p80"),
        baseline.get("depth_p95"),
    )
    return {
        "depth_percentile": depth_pct,
        "spread_percentile": spread_pct,
        "volatility_z": current_metrics.get("volatility_z", 0.0),
        "baseline_missing": 0.0,
    }


def apply_regime_penalties(
    components: Dict[str, float],
    regime_features: Dict[str, float],
    config: DiagnosticsConfig,
) -> Tuple[Dict[str, float], Dict[str, float], List[str]]:
    """Apply regime penalties to liquidity score components."""
    adjusted = dict(components)
    reasons: List[str] = []
    multipliers: Dict[str, float] = {}

    vol_z = float(regime_features.get("volatility_z", 0.0))
    depth_pctl = float(regime_features.get("depth_percentile", 1.0))
    spread_pctl = float(regime_features.get("spread_percentile", 0.0))

    if vol_z > config.regime_vol_z_threshold:
        adjusted["stability_factor"] *= config.regime_penalty_vol_mult
        multipliers["regime_vol_multiplier"] = config.regime_penalty_vol_mult
        reasons.append("REGIME_VOL_HIGH")

    if depth_pctl < config.regime_depth_pctl_floor:
        adjusted["normalized_depth"] = min(adjusted["normalized_depth"], 0.5)
        reasons.append("REGIME_DEPTH_LOW")

    if spread_pctl > config.regime_spread_pctl_ceil:
        adjusted["inverse_spread"] *= config.regime_penalty_spread_mult
        multipliers["regime_spread_multiplier"] = config.regime_penalty_spread_mult
        reasons.append("REGIME_SPREAD_WIDE")

    if regime_features.get("baseline_missing"):
        reasons.append("BASELINE_MISSING_CONSERVATIVE_ASSUMPTION")

    return adjusted, multipliers, reasons
