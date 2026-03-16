import json

from diagnostics.clustering import PortfolioState
from diagnostics.config import DiagnosticsConfig
from diagnostics.context import DiagnosticsContext
from diagnostics.gates import pipeline_decision
from diagnostics.models import MarketState, OrderBookSnapshot, StrategyIntent
from diagnostics.repricing import ScheduledEvent


def test_shadow_mode_logging(tmp_path) -> None:
    log_path = tmp_path / "shadow.jsonl"
    cfg = DiagnosticsConfig(gates_enabled=False, shadow_log_path=str(log_path))

    state = MarketState(
        market_ticker="TEST",
        category="weather",
        ts_ms=1_700_000_000_000,
        orderbook=OrderBookSnapshot(ts_ms=1_700_000_000_000, yes_bids=[], no_bids=[]),
        recent_trades=[],
    )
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
    portfolio = PortfolioState(exposures_by_cluster={}, total_aum_usd=1_000_000)
    scheduled_events = [ScheduledEvent(name="CPI", ts_ms=1_700_000_000_000, event_type="macro")]

    context = DiagnosticsContext(storage=None, config=cfg)
    decision = pipeline_decision(context, state, intent, scheduled_events, portfolio)

    assert decision["allow"] is True

    with open(log_path, "r", encoding="utf-8") as handle:
        entry = json.loads(handle.readline())

    assert entry["would_block"] is True
    assert entry["market_ticker"] == "TEST"
