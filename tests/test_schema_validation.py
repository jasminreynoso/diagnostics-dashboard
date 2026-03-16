from datetime import datetime, timezone

import pytest

from ingestion.schemas import MarketSnapshot, OrderBookSnapshot, TradePrint


def test_market_snapshot_validation_required_fields() -> None:
    ts = datetime.now(timezone.utc)
    snapshot = MarketSnapshot(
        market_id="MKT1",
        status="active",
        snapshot_ts=ts,
        data={"title": "Test"},
    )
    assert snapshot.market_id == "MKT1"
    assert snapshot.snapshot_ts.tzinfo is not None

    with pytest.raises(Exception):
        MarketSnapshot(status="active", snapshot_ts=ts, data={})


def test_orderbook_snapshot_validation_required_fields() -> None:
    ts = datetime.now(timezone.utc)
    snapshot = OrderBookSnapshot(
        market_id="MKT2",
        snapshot_ts=ts,
        best_bid=0.4,
        best_ask=0.6,
    )
    assert snapshot.market_id == "MKT2"
    assert snapshot.snapshot_ts.tzinfo is not None

    with pytest.raises(Exception):
        OrderBookSnapshot(snapshot_ts=ts)


def test_trade_print_validation_required_fields() -> None:
    ts = datetime.now(timezone.utc)
    trade = TradePrint(
        market_id="MKT3",
        trade_id="T1",
        price=0.5,
        size=10,
        side="buy",
        ts=ts,
    )
    assert trade.trade_id == "T1"
    assert trade.ts.tzinfo is not None

    with pytest.raises(Exception):
        TradePrint(market_id="MKT3", trade_id="T1", price=0.5, size=10, side="buy")
