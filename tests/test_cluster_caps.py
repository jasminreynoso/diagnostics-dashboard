from diagnostics.clustering import ClusterExposureCheck, PortfolioState
from diagnostics.config import DiagnosticsConfig
from diagnostics.models import StrategyIntent


def test_cluster_caps() -> None:
    cfg = DiagnosticsConfig(cluster_cap_frac=0.3, cluster_cap_frac_stress=0.2)
    checker = ClusterExposureCheck(cfg)
    portfolio = PortfolioState(
        exposures_by_cluster={"EVT": 150_000},
        total_aum_usd=500_000,
        stress_regime_active=True,
    )
    intent = StrategyIntent(
        strategy_id="s1",
        market_ticker="EVT-01",
        category="weather",
        side="YES",
        p_hat=0.6,
        p_implied=0.5,
        edge_net_before_slippage=0.1,
        uncertainty=0.1,
        target_notional_usd=100_000,
    )
    result = checker.evaluate(intent, portfolio, metadata={"event_ticker": "EVT"})

    assert result.gate_pass is False
    assert "CLUSTER_CAP_STRESS_ACTIVE" in result.reasons
    assert "CLUSTER_CAP_EXCEEDED" in result.reasons
