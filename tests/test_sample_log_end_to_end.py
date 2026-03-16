from pathlib import Path

from diagnostics import cli
from diagnostics.sample_logs import generate_logs


def test_sample_log_end_to_end(tmp_path) -> None:
    log_path = tmp_path / "sample_shadow.jsonl"
    out_dir = tmp_path / "out"
    db_path = tmp_path / "diag.db"

    generate_logs(str(log_path), n_markets=5, minutes=5, seed=1337)
    cli.main(["run_once", "--shadow_log", str(log_path), "--db", str(db_path), "--out_dir", str(out_dir)])

    expected = [
        "category_summary.csv",
        "slippage_curves.csv",
        "edge_retention_by_size.csv",
        "capacity_by_regime.csv",
        "deployable_capital_by_category.csv",
        "deployable_capital_by_market.csv",
        "macro_window_block_stats.csv",
        "scaling_convexity_by_category.csv",
        "cluster_exposure_summary.csv",
    ]
    for name in expected:
        path = out_dir / name
        assert path.exists()
        assert path.stat().st_size > 0
