import json

from diagnostics.maintenance import ingest_metrics
from diagnostics.storage import DiagnosticsStorage


def test_ingest_raw_snapshot_derives_metrics(tmp_path) -> None:
    db_path = tmp_path / "diag.db"
    log_path = tmp_path / "shadow.jsonl"
    entry = {
        "market_ticker": "TEST",
        "category": "weather",
        "ts_ms": 1_700_000_000_000,
        "orderbook_yes_bids": [{"price_cents": 45, "qty": 10}],
        "orderbook_no_bids": [{"price_cents": 40, "qty": 10}],
        "orderbook_ts_ms": 1_700_000_000_000,
    }
    with open(log_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")

    ingest_metrics(str(db_path), str(log_path))

    storage = DiagnosticsStorage(str(db_path))
    df = storage.get_orderbook_metrics("TEST", 1_699_999_000_000, 1_700_001_000_000)
    assert df.shape[0] == 1
    assert df.iloc[0]["mid_yes_cents"] == 52.5
    assert df.iloc[0]["spread_yes_cents"] == 15.0
