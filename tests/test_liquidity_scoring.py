from diagnostics.config import DiagnosticsConfig
from diagnostics.liquidity import LiquidityDiagnosticsEngine
from diagnostics.models import MarketState, OrderBookSnapshot, StrategyIntent


def _build_state(spread_bid: int, spread_ask: int, qty: int) -> MarketState:
    orderbook = OrderBookSnapshot(
        ts_ms=1_700_000_000_000,
        yes_bids=[{"price_cents": spread_bid, "qty": qty}],
        no_bids=[{"price_cents": 100 - spread_ask, "qty": qty}],
    )
    return MarketState(
        market_ticker="TEST",
        category="weather",
        ts_ms=1_700_000_000_000,
        orderbook=orderbook,
        recent_trades=[
            {"ts_ms": 1_700_000_000_000, "price_cents": 50, "qty": 10, "side": "YES"}
        ],
    )


def test_liquidity_scoring() -> None:
    cfg = DiagnosticsConfig(
        min_liq_score_default=0,
        max_slippage_pct_default=1,
        min_edge_retention_default=0,
    )
    engine = LiquidityDiagnosticsEngine(cfg)
    intent = StrategyIntent(
        strategy_id="s1",
        market_ticker="TEST",
        category="weather",
        side="YES",
        p_hat=0.6,
        p_implied=0.5,
        edge_net_before_slippage=0.1,
        uncertainty=0.1,
        target_notional_usd=50_000,
    )

    low_depth = _build_state(45, 55, qty=10)
    high_depth = _build_state(48, 52, qty=500)

    low_score = engine.score_market(low_depth, intent).liquidity_score
    high_score = engine.score_market(high_depth, intent).liquidity_score

    assert high_score > low_score
