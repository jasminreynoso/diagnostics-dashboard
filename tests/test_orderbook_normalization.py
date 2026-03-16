from ingestion.models import normalize_orderbook_response


def test_orderbook_normalization() -> None:
    payload = {
        "orderbook": {
            "ts_ms": 1_700_000_000_000,
            "yes_bids": [{"price_cents": 45, "qty": 10}],
            "no_bids": [{"price_cents": 40, "qty": 12}],
        }
    }
    snapshot = normalize_orderbook_response(payload)
    assert snapshot.ts_ms == 1_700_000_000_000
    assert snapshot.yes_bids[0].price_cents == 45
    assert snapshot.no_bids[0].price_cents == 40
