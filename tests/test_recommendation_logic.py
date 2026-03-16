import pytest

from odds.weather.model import compute_probability
from odds.weather.types import ForecastData


def test_positive_edge_should_bet() -> None:
    forecast = ForecastData(forecast_value_f=70.0, forecast_generated_ts_ms=None)
    result = compute_probability(
        forecast=forecast,
        sigma_f=4.0,
        threshold_f=60.0,
        comparator=">=",
        sample_count=200,
        station_id="STATION",
        provenance={},
        price_yes=0.75,
        min_edge=0.02,
        max_uncertainty=0.2,
        fees_pct=0.0,
        slippage_pct=0.0,
    )
    assert result.recommendation is not None
    assert result.recommendation.should_bet is True
    assert result.recommendation.contracts > 0


def test_edge_below_min_no_bet() -> None:
    forecast = ForecastData(forecast_value_f=70.0, forecast_generated_ts_ms=None)
    result = compute_probability(
        forecast=forecast,
        sigma_f=5.0,
        threshold_f=69.0,
        comparator=">=",
        sample_count=100,
        station_id="STATION",
        provenance={},
        price_yes=0.55,
        min_edge=0.05,
        max_uncertainty=0.2,
        fees_pct=0.0,
        slippage_pct=0.0,
    )
    assert result.recommendation is not None
    assert result.recommendation.should_bet is False
    assert "EDGE_BELOW_MIN" in result.recommendation.reasons


def test_expected_profit_uses_edge_net() -> None:
    forecast = ForecastData(forecast_value_f=70.0, forecast_generated_ts_ms=None)
    result = compute_probability(
        forecast=forecast,
        sigma_f=5.0,
        threshold_f=60.0,
        comparator=">=",
        sample_count=200,
        station_id="STATION",
        provenance={},
        price_yes=0.8,
        min_edge=0.02,
        max_uncertainty=0.2,
        fees_pct=0.0,
        slippage_pct=0.0,
    )
    assert result.p_hat is not None
    assert result.recommendation is not None
    edge_net = result.p_hat - 0.8
    assert result.recommendation.expected_profit_usd == pytest.approx(
        result.recommendation.contracts * edge_net, rel=1e-6
    )
