import pandas as pd

from dashboard.drift import compute_drift_report


def test_dashboard_diff_flags() -> None:
    current = pd.DataFrame(
        {
            "category": ["weather"],
            "deployable_capital_70": [80.0],
            "deployable_capital_normal": [80.0],
            "deployable_capital_stress": [40.0],
            "retention_50k": [0.7],
            "liquidity_median": [70.0],
            "stress_time_share": [0.5],
            "top_cluster_concentration": [0.4],
        }
    )
    previous = pd.DataFrame(
        {
            "category": ["weather"],
            "deployable_capital_70": [120.0],
            "deployable_capital_normal": [120.0],
            "deployable_capital_stress": [60.0],
            "retention_50k": [0.8],
            "liquidity_median": [80.0],
            "stress_time_share": [0.3],
            "top_cluster_concentration": [0.3],
        }
    )

    drift = compute_drift_report(current, previous)
    assert bool(drift.loc[0, "flag_deployable_drop_20pct"]) is True
    assert bool(drift.loc[0, "flag_retention_drop_10pct"]) is True
    assert bool(drift.loc[0, "flag_stress_time_up_15pct"]) is True
