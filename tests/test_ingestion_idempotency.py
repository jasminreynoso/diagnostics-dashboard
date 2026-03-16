from datetime import datetime, timezone

from ingestion.kalshi_ingestor import KalshiIngestor
from ingestion.storage import Storage


class MockKalshiClient:
    def __init__(self) -> None:
        self.trades_calls = 0

    def get_markets(self):
        return {"markets": [{"id": "MKT1", "status": "active", "title": "Test"}]}

    def get_orderbook(self, market_id: str):
        return {"orderbook": {"bids": [[0.4, 10]], "asks": [[0.6, 12]]}}

    def get_trades(self, market_id: str, since_ts=None):
        self.trades_calls += 1
        ts = datetime(2024, 1, 1, tzinfo=timezone.utc).isoformat()
        return {"trades": [{"trade_id": "T1", "price": 0.55, "size": 5, "side": "buy", "ts": ts}]}


def test_trade_idempotency(tmp_path) -> None:
    db_path = tmp_path / "test.db"
    storage = Storage(str(db_path))
    client = MockKalshiClient()
    ingestor = KalshiIngestor(client, storage)

    ingestor.ingest_once()
    ingestor.ingest_once()

    assert storage.get_trade_count() == 1


def test_orderbook_metrics_idempotency(tmp_path) -> None:
    from diagnostics.storage import DiagnosticsStorage

    db_path = tmp_path / "diag.db"
    storage = DiagnosticsStorage(str(db_path))
    row = {
        "market_ticker": "TEST",
        "category": "weather",
        "ts_ms": 1_700_000_000_000,
        "mid_yes_cents": 50.0,
        "spread_yes_cents": 2.0,
        "depth_band_usd": 100.0,
        "depth_top3_usd": 50.0,
        "trade_intensity": 1.0,
    }
    first = storage.insert_orderbook_metrics([row])
    second = storage.insert_orderbook_metrics([row])

    assert first == 1
    assert second == 0
