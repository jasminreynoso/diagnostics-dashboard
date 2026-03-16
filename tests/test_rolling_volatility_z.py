from diagnostics.rolling import RollingFeatureComputer
from diagnostics.storage import DiagnosticsStorage


def test_rolling_volatility_z(tmp_path) -> None:
    db_path = tmp_path / "diag.db"
    storage = DiagnosticsStorage(str(db_path))
    computer = RollingFeatureComputer()

    mid = 50.0
    vol_z = 0.0
    for i in range(10):
        vol_z = computer.update_cache_and_get_vol_z(
            storage,
            "TEST",
            1_700_000_000_000 + i * 1000,
            mid,
            baseline_mean=0.0,
            baseline_std=0.01,
        )
    assert abs(vol_z) < 1.0

    vol_z_jump = computer.update_cache_and_get_vol_z(
        storage,
        "TEST",
        1_700_000_020_000,
        80.0,
        baseline_mean=0.0,
        baseline_std=0.01,
    )
    assert vol_z_jump > 1.0
