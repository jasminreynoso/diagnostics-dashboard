from dashboard.odds_tab_data import OddsSizingInputs, build_odds_table
from odds.weather.types import OddsResult, Recommendation, WeatherMarketSpec


class DummyService:
    def __init__(self) -> None:
        self.calls = []

    def compute(self, spec: WeatherMarketSpec, **kwargs) -> OddsResult:
        self.calls.append((spec, kwargs))
        rec = Recommendation(
            should_bet=True,
            side="YES",
            bet_usd=100.0,
            contracts=100,
            expected_profit_usd=5.0,
            expected_roi_on_stake=0.05,
            edge_gross=0.05,
            edge_net=0.05,
            price_used=0.5,
            reasons=["PASSED"],
        )
        return OddsResult(
            p_hat=0.55,
            uncertainty=0.1,
            comparator=">=",
            threshold_f=60.0,
            forecast_value_f=70.0,
            sigma_f=5.0,
            sample_count=100,
            station_id="STATION",
            provenance={},
            p_implied=0.5,
            edge=0.05,
            recommended_side="YES",
            recommendation=rec,
        )


def test_build_odds_table() -> None:
    service = DummyService()
    sizing = OddsSizingInputs(
        bankroll_usd=1000.0,
        max_bet_usd=500.0,
        fractional_kelly=0.5,
        min_edge=0.02,
        max_uncertainty=0.12,
        fees_pct=0.0,
        slippage_pct=0.0,
    )

    def spec_provider(_: str) -> WeatherMarketSpec:
        return WeatherMarketSpec(
            location_name="NYC",
            lat=40.71,
            lon=-74.0,
            date="2024-01-01",
            temp_type="HIGH",
            comparator=">=",
            threshold_f=60.0,
        )

    def price_provider(_: str) -> tuple[float, float | None, list[str]]:
        return 0.5, None, []

    table = build_odds_table(
        tickers=["TEST"],
        spec_provider=spec_provider,
        price_provider=price_provider,
        service=service,
        sizing=sizing,
    )

    assert not table.empty
    assert bool(table.loc[0, "should_bet"]) is True
    assert table.loc[0, "contracts"] == 100
