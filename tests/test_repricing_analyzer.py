from diagnostics.config import DiagnosticsConfig
from diagnostics.repricing import RepricingWindowAnalyzer


def test_repricing_analyzer() -> None:
    cfg = DiagnosticsConfig(
        stabilization_band_pct=0.002,
        stabilization_hold_sec=5,
        reprice_shock_move_pct=0.01,
        macro_no_trade_window_sec=10,
    )
    analyzer = RepricingWindowAnalyzer(cfg)
    base_ts = 1_700_000_000_000
    mid_series = [
        (base_ts, 50.0),
        (base_ts + 1_000, 50.5),
        (base_ts + 2_000, 51.0),
        (base_ts + 3_000, 51.0),
        (base_ts + 4_000, 51.0),
        (base_ts + 5_000, 51.0),
        (base_ts + 6_000, 51.0),
    ]
    scheduled_events = []
    result = analyzer.analyze(mid_series, base_ts + 6_000, scheduled_events)

    assert result.median_stabilization_s is not None
    assert result.median_stabilization_s >= 0
