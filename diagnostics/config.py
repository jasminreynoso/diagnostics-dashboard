"""Configuration utilities for diagnostics."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any, Dict


@dataclass(frozen=True)
class DiagnosticsConfig:
    """Runtime configuration loaded from environment variables."""

    min_liq_score_default: float = 65.0
    max_slippage_pct_default: float = 0.005
    min_edge_retention_default: float = 0.70
    edge_throttle_rolling_min: float = 0.60
    macro_no_trade_window_sec: int = 60
    stabilization_band_pct: float = 0.002
    stabilization_hold_sec: int = 60
    reprice_shock_move_pct: float = 0.01
    regime_vol_z_threshold: float = 2.0
    regime_penalty_vol_mult: float = 0.7
    regime_depth_pctl_floor: float = 0.20
    regime_spread_pctl_ceil: float = 0.80
    regime_penalty_spread_mult: float = 0.75
    cluster_cap_frac: float = 0.30
    cluster_cap_frac_stress: float = 0.20
    stress_vol_regime_z: float = 2.0
    shadow_mode: bool = True
    gates_enabled: bool = False
    random_seed: int = 1337
    depth_scale_usd: float = 200_000.0
    depth_window_cents: int = 5
    spread_k: float = 2.0
    ewma_lambda: float = 0.94
    vol_lookback_sec: int = 30
    vol_scale: float = 0.02
    trade_count_scale: float = 20.0
    trade_vol_scale: float = 500.0
    shadow_log_path: str = "./shadow.jsonl"
    category_overrides: Dict[str, Dict[str, Any]] = None

    @classmethod
    def from_env(cls) -> "DiagnosticsConfig":
        overrides_raw = os.getenv("CATEGORY_OVERRIDES", "")
        overrides: Dict[str, Dict[str, Any]] = {}
        if overrides_raw:
            try:
                overrides = json.loads(overrides_raw)
            except json.JSONDecodeError:
                overrides = {}

        return cls(
            min_liq_score_default=float(os.getenv("MIN_LIQ_SCORE_DEFAULT", "65")),
            max_slippage_pct_default=float(os.getenv("MAX_SLIPPAGE_PCT_DEFAULT", "0.005")),
            min_edge_retention_default=float(os.getenv("MIN_EDGE_RETENTION_DEFAULT", "0.70")),
            edge_throttle_rolling_min=float(os.getenv("EDGE_THROTTLE_ROLLING_MIN", "0.60")),
            macro_no_trade_window_sec=int(os.getenv("MACRO_NO_TRADE_WINDOW_SEC", "60")),
            stabilization_band_pct=float(os.getenv("STABILIZATION_BAND_PCT", "0.002")),
            stabilization_hold_sec=int(os.getenv("STABILIZATION_HOLD_SEC", "60")),
            reprice_shock_move_pct=float(os.getenv("REPRICE_SHOCK_MOVE_PCT", "0.01")),
            regime_vol_z_threshold=float(os.getenv("REGIME_VOL_Z_THRESHOLD", "2.0")),
            regime_penalty_vol_mult=float(os.getenv("REGIME_PENALTY_VOL_MULT", "0.7")),
            regime_depth_pctl_floor=float(os.getenv("REGIME_DEPTH_PCTL_FLOOR", "0.20")),
            regime_spread_pctl_ceil=float(os.getenv("REGIME_SPREAD_PCTL_CEIL", "0.80")),
            regime_penalty_spread_mult=float(os.getenv("REGIME_PENALTY_SPREAD_MULT", "0.75")),
            cluster_cap_frac=float(os.getenv("CLUSTER_CAP_FRAC", "0.30")),
            cluster_cap_frac_stress=float(os.getenv("CLUSTER_CAP_FRAC_STRESS", "0.20")),
            stress_vol_regime_z=float(os.getenv("STRESS_VOL_REGIME_Z", "2.0")),
            shadow_mode=os.getenv("SHADOW_MODE", "true").lower() == "true",
            gates_enabled=os.getenv("GATES_ENABLED", "false").lower() == "true",
            random_seed=int(os.getenv("RANDOM_SEED", "1337")),
            depth_scale_usd=float(os.getenv("DEPTH_SCALE_USD", "200000")),
            depth_window_cents=int(os.getenv("DEPTH_WINDOW_CENTS", "5")),
            spread_k=float(os.getenv("SPREAD_K", "2.0")),
            ewma_lambda=float(os.getenv("EWMA_LAMBDA", "0.94")),
            vol_lookback_sec=int(os.getenv("VOL_LOOKBACK_SEC", "30")),
            vol_scale=float(os.getenv("VOL_SCALE", "0.02")),
            trade_count_scale=float(os.getenv("TRADE_COUNT_SCALE", "20")),
            trade_vol_scale=float(os.getenv("TRADE_VOL_SCALE", "500")),
            shadow_log_path=os.getenv("SHADOW_LOG_PATH", "./shadow.jsonl"),
            category_overrides=overrides,
        )

    def thresholds_for_category(self, category: str) -> Dict[str, Any]:
        """Return threshold overrides for a category."""
        overrides = self.category_overrides or {}
        return overrides.get(category, {})
