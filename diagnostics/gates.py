"""Pipeline orchestration for diagnostics gates."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from diagnostics.clustering import ClusterExposureCheck, PortfolioState
from diagnostics.config import DiagnosticsConfig
from diagnostics.context import DiagnosticsContext
from diagnostics.liquidity import LiquidityDiagnosticsEngine, _to_yes_price
from diagnostics.models import MarketState, StrategyIntent
from diagnostics.repricing import RepricingWindowAnalyzer, ScheduledEvent
from diagnostics.shadow import log_shadow


class RiskEngine:
    """Stub risk engine that can veto sizing decisions."""

    def approve(self, intent: StrategyIntent) -> bool:
        return True


class StrategyIntentExecution:
    """Stub execution system to demonstrate veto wiring."""

    def execute(self, intent: StrategyIntent) -> bool:
        return True


def _build_mid_series(state: MarketState) -> List[tuple[int, float]]:
    series = []
    for trade in state.recent_trades:
        series.append((trade.ts_ms, _to_yes_price(trade.side, trade.price_cents)))
    return sorted(series, key=lambda item: item[0])


def evaluate_intent(
    context: DiagnosticsContext,
    state: MarketState,
    intent: StrategyIntent,
    scheduled_events: List[ScheduledEvent],
    portfolio_state: PortfolioState,
    baselines: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Evaluate all diagnostics gates in fixed order."""
    cfg = context.config
    liquidity_engine = LiquidityDiagnosticsEngine(cfg)
    repricing_engine = RepricingWindowAnalyzer(cfg)
    cluster_engine = ClusterExposureCheck(cfg)
    risk_engine = RiskEngine()

    baselines = baselines or {}
    regime_features = baselines.get("regime_features", {})

    mid_series = _build_mid_series(state)
    repricing_result = repricing_engine.analyze(
        mid_series, state.ts_ms, scheduled_events
    )

    min_score_override = 10.0 if repricing_result.median_stabilization_s and repricing_result.median_stabilization_s > 45 else 0.0

    liquidity_result = liquidity_engine.score_market(
        state,
        intent,
        regime_features=regime_features,
        storage=context.storage,
        min_score_override=min_score_override,
    )

    cluster_result = cluster_engine.evaluate(intent, portfolio_state, baselines.get("metadata", {}))

    risk_pass = risk_engine.approve(intent)
    execution_pass = StrategyIntentExecution().execute(intent)

    return {
        "liquidity": liquidity_result,
        "repricing": repricing_result,
        "cluster": cluster_result,
        "risk_pass": risk_pass,
        "execution_pass": execution_pass,
    }


def pipeline_decision(
    context: DiagnosticsContext,
    state: MarketState,
    intent: StrategyIntent,
    scheduled_events: List[ScheduledEvent],
    portfolio_state: PortfolioState,
    baselines: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run the mandatory pipeline and return decision with reasons."""
    cfg = context.config
    results = evaluate_intent(context, state, intent, scheduled_events, portfolio_state, baselines)

    reasons: List[str] = []
    allow = True

    if not results["liquidity"].gate_pass:
        reasons.extend(results["liquidity"].reasons)
        allow = False
    if not results["repricing"].gate_pass:
        reasons.extend(results["repricing"].reasons)
        allow = False
    if not results["cluster"].gate_pass:
        reasons.extend(results["cluster"].reasons)
        allow = False
    if not results["risk_pass"]:
        reasons.append("RISK_VETO")
        allow = False
    if not results["execution_pass"]:
        reasons.append("EXECUTION_VETO")
        allow = False

    if not cfg.gates_enabled:
        allow = True

    log_shadow(state, intent, results, cfg)

    return {
        "allow": allow,
        "reasons": reasons,
        "results": results,
    }


if __name__ == "__main__":
    example_state = MarketState(
        market_ticker="WX-RAIN-2025",
        category="weather",
        ts_ms=1_700_000_000_000,
        orderbook={
            "ts_ms": 1_700_000_000_000,
            "yes_bids": [{"price_cents": 45, "qty": 200}],
            "no_bids": [{"price_cents": 55, "qty": 200}],
        },
        recent_trades=[
            {"ts_ms": 1_700_000_000_000, "price_cents": 46, "qty": 10, "side": "YES"},
            {"ts_ms": 1_700_000_010_000, "price_cents": 48, "qty": 12, "side": "YES"},
            {"ts_ms": 1_700_000_020_000, "price_cents": 47, "qty": 8, "side": "YES"},
        ],
    )
    example_intent = StrategyIntent(
        strategy_id="strat-1",
        market_ticker="WX-RAIN-2025",
        category="weather",
        side="YES",
        p_hat=0.55,
        p_implied=0.47,
        edge_net_before_slippage=0.05,
        uncertainty=0.1,
        target_notional_usd=50_000,
    )
    scheduled = [ScheduledEvent(name="CPI", ts_ms=1_700_000_030_000, event_type="macro")]
    portfolio = PortfolioState(exposures_by_cluster={}, total_aum_usd=1_000_000)
    context = DiagnosticsContext(storage=None, config=DiagnosticsConfig.from_env())
    decision = pipeline_decision(context, example_state, example_intent, scheduled, portfolio)
    print(decision["allow"], decision["reasons"])
