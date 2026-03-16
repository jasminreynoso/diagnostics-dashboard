import numpy as np

from diagnostics.baselines import BaselineBuilder
from diagnostics.storage import DiagnosticsStorage


def test_baselines_percentiles(tmp_path) -> None:
    db_path = tmp_path / "diag.db"
    storage = DiagnosticsStorage(str(db_path))
    base_ts = 1_700_000_000_000

    rows = []
    spreads = np.arange(1, 101)
    depths = np.arange(100, 200)
    for i in range(100):
        rows.append(
            {
                "market_ticker": "TEST",
                "category": "weather",
                "ts_ms": base_ts + i * 1000,
                "mid_yes_cents": 50.0,
                "spread_yes_cents": float(spreads[i]),
                "depth_band_usd": float(depths[i]),
                "depth_top3_usd": 0.0,
                "trade_intensity": float(i),
            }
        )
    storage.insert_orderbook_metrics(rows)

    builder = BaselineBuilder(min_samples=10)
    baseline = builder.build_market_baseline(storage, "TEST", base_ts + 100_000)

    assert baseline["spread_p50"] == np.percentile(spreads, 50)
    assert baseline["depth_p20"] == np.percentile(depths, 20)
