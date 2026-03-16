from diagnostics.liquidity import simulate_slippage_pct
from diagnostics.models import OrderBookSnapshot


def test_slippage_simulation() -> None:
    orderbook = OrderBookSnapshot(
        ts_ms=1_700_000_000_000,
        yes_bids=[
            {"price_cents": 49, "qty": 5_000},
            {"price_cents": 48, "qty": 5_000},
        ],
        no_bids=[
            {"price_cents": 51, "qty": 5_000},
            {"price_cents": 50, "qty": 5_000},
        ],
    )

    small_slip, _ = simulate_slippage_pct(orderbook, "YES", 1_000)
    big_slip, _ = simulate_slippage_pct(orderbook, "YES", 100_000)

    assert big_slip >= small_slip
