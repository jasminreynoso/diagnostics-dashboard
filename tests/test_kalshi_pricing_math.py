from odds.kalshi_pricing import compute_market_prices


def test_compute_market_prices_implied_ask() -> None:
    orderbook = {
        "orderbook": {
            "yes_bids": [{"price_cents": 60, "qty": 10}],
            "no_bids": [{"price_cents": 35, "qty": 12}],
            "ts_ms": 0,
        }
    }
    prices = compute_market_prices(orderbook)
    assert prices.price_yes == 0.65
    assert prices.price_no == 0.4
    assert prices.p_implied_mid == 0.625
    assert prices.spread_yes == 0.05


def test_compute_market_prices_fallback_bid() -> None:
    orderbook = {
        "orderbook": {
            "yes_bids": [{"price_cents": 52, "qty": 5}],
            "no_bids": [],
            "ts_ms": 0,
        }
    }
    prices = compute_market_prices(orderbook)
    assert prices.price_yes == 0.52
    assert prices.price_no == 0.48
    assert "NO_NO_BIDS" in prices.reasons
