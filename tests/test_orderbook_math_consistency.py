from diagnostics.liquidity import simulate_slippage_pct
from diagnostics.orderbook_math import (
    compute_depth_band_usd,
    compute_depth_top3_usd,
    derive_best_bid_ask_mid_spread,
    simulate_fill_avg_price,
)
from diagnostics.rolling import RollingFeatureComputer
from diagnostics.models import MarketState, OrderBookSnapshot


def test_orderbook_math_consistency() -> None:
    snapshot = OrderBookSnapshot(
        ts_ms=1_700_000_000_000,
        yes_bids=[{"price_cents": 45, "qty": 100}],
        no_bids=[
            {"price_cents": 55, "qty": 50},
            {"price_cents": 50, "qty": 50},
            {"price_cents": 45, "qty": 50},
        ],
    )
    state = MarketState(
        market_ticker="TEST",
        category="weather",
        ts_ms=1_700_000_000_000,
        orderbook=snapshot,
        recent_trades=[],
    )
    rolling = RollingFeatureComputer()
    metrics = rolling.compute_metrics(state)

    assert metrics["depth_top3_usd"] == compute_depth_top3_usd(snapshot, side="YES")
    assert metrics["depth_band_usd"] == compute_depth_band_usd(
        snapshot, side="YES", band_cents=rolling.config.depth_window_cents
    )

    book = derive_best_bid_ask_mid_spread(snapshot)
    mid = book["mid_yes"]
    qty_needed = 50_000 / (mid / 100.0)
    fill_price = simulate_fill_avg_price(snapshot, "YES", qty_needed)
    slippage_pct, _ = simulate_slippage_pct(snapshot, "YES", 50_000)
    expected = abs((fill_price - mid) / mid)
    assert abs(slippage_pct - expected) < 1e-9
