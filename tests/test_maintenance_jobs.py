import json

from diagnostics.maintenance import build_baselines, ingest_metrics
from diagnostics.storage import DiagnosticsStorage


def test_maintenance_jobs(tmp_path) -> None:
    db_path = tmp_path / "diag.db"
    log_path = tmp_path / "shadow.jsonl"

    entry = {
        "market_ticker": "TEST",
        "category": "weather",
        "ts_ms": 1_700_000_000_000,
        "orderbook_yes_bids": [{"price_cents": 45, "qty": 10}],
        "orderbook_no_bids": [{"price_cents": 55, "qty": 10}],
        "orderbook_ts_ms": 1_700_000_000_000,
    }
    with open(log_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")

    inserted_first = ingest_metrics(str(db_path), str(log_path))
    inserted_second = ingest_metrics(str(db_path), str(log_path))

    assert inserted_first == 1
    assert inserted_second == 0

    count = build_baselines(str(db_path), 1_700_000_010_000)
    assert count == 1
