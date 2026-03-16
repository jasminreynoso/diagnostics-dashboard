from diagnostics.models import OrderBookSnapshot


def test_orderbook_helpers() -> None:
    orderbook = OrderBookSnapshot(
        ts_ms=1_700_000_000_000,
        yes_bids=[{"price_cents": 45, "qty": 10}, {"price_cents": 50, "qty": 5}],
        no_bids=[{"price_cents": 40, "qty": 7}],
    )

    assert orderbook.best_yes_bid == 50
    assert orderbook.best_no_bid == 40
    assert orderbook.best_yes_ask == 60
    assert orderbook.best_no_ask == 50
    assert orderbook.mid_yes == (50 + 60) / 2
    assert orderbook.spread_yes == (60 - 50)
