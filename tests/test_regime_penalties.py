from diagnostics.config import DiagnosticsConfig
from diagnostics.regime import apply_regime_penalties


def test_regime_penalties() -> None:
    cfg = DiagnosticsConfig(regime_vol_z_threshold=2.0, regime_penalty_vol_mult=0.7)
    components = {
        "normalized_depth": 0.8,
        "inverse_spread": 0.9,
        "stability_factor": 1.0,
        "trade_intensity_factor": 0.5,
    }
    regime_features = {"volatility_z": 3.0, "depth_percentile": 0.5, "spread_percentile": 0.2}

    adjusted, multipliers, reasons = apply_regime_penalties(components, regime_features, cfg)

    assert adjusted["stability_factor"] == components["stability_factor"] * cfg.regime_penalty_vol_mult
    assert multipliers["regime_vol_multiplier"] == cfg.regime_penalty_vol_mult
    assert "REGIME_VOL_HIGH" in reasons
