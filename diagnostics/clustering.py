"""Cluster assignment and exposure cap checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from diagnostics.config import DiagnosticsConfig
from diagnostics.models import ClusterGateResult, StrategyIntent


def assign_cluster(market_ticker: str, category: str, metadata: Dict[str, str]) -> str:
    """Assign a cluster identifier based on metadata heuristics."""
    underlying = metadata.get("underlying_event_id") if metadata else None
    if underlying:
        return str(underlying)

    event_ticker = metadata.get("event_ticker") if metadata else None
    strike = metadata.get("strike") if metadata else None
    if event_ticker:
        if strike is not None:
            try:
                strike_bucket = int(round(float(strike)))
            except (TypeError, ValueError):
                strike_bucket = 0
            return f"{event_ticker}:{strike_bucket}"
        return str(event_ticker)

    if "-" in market_ticker:
        return market_ticker.split("-")[0]
    if "_" in market_ticker:
        return market_ticker.split("_")[0]

    return f"{category}:default"


@dataclass(frozen=True)
class PortfolioState:
    """Portfolio exposure inputs for cluster caps."""

    exposures_by_cluster: Dict[str, float]
    total_aum_usd: float
    stress_regime_active: bool = False


class ClusterExposureCheck:
    """Check cluster exposure caps."""

    def __init__(self, config: Optional[DiagnosticsConfig] = None) -> None:
        self.config = config or DiagnosticsConfig.from_env()

    def evaluate(
        self,
        intent: StrategyIntent,
        portfolio_state: PortfolioState,
        metadata: Dict[str, str],
    ) -> ClusterGateResult:
        cluster_id = assign_cluster(intent.market_ticker, intent.category, metadata)
        cap = (
            self.config.cluster_cap_frac_stress
            if portfolio_state.stress_regime_active
            else self.config.cluster_cap_frac
        )
        reasons = []
        total_aum = max(portfolio_state.total_aum_usd, 1e-9)
        current_exposure = portfolio_state.exposures_by_cluster.get(cluster_id, 0.0)
        projected_exposure = current_exposure + intent.target_notional_usd
        exposure_frac = projected_exposure / total_aum

        if portfolio_state.stress_regime_active:
            reasons.append("CLUSTER_CAP_STRESS_ACTIVE")

        if exposure_frac > cap:
            reasons.append("CLUSTER_CAP_EXCEEDED")

        gate_pass = "CLUSTER_CAP_EXCEEDED" not in reasons

        return ClusterGateResult(
            gate_pass=gate_pass,
            cluster_id=cluster_id,
            cluster_exposure_frac=exposure_frac,
            cluster_cap_frac=cap,
            reasons=reasons,
        )
