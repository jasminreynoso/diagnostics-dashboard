from diagnostics.storage import DiagnosticsStorage


def test_storage_idempotency(tmp_path) -> None:
    db_path = tmp_path / "diag.db"
    storage = DiagnosticsStorage(str(db_path))
    rows = [
        {
            "market_ticker": "TEST",
            "category": "weather",
            "ts_ms": 1_700_000_000_000,
            "mid_yes_cents": 50.0,
            "spread_yes_cents": 2.0,
            "depth_band_usd": 1000.0,
            "depth_top3_usd": 500.0,
            "trade_intensity": 5.0,
        }
    ]
    inserted_first = storage.insert_orderbook_metrics(rows)
    inserted_second = storage.insert_orderbook_metrics(rows)

    assert inserted_first == 1
    assert inserted_second == 0
