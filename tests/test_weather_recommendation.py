import pytest

from odds.weather.model import compute_probability
from odds.weather.types import ForecastData


def test_positive_edge_recommendation_yes() -> None:
    forecast = ForecastData(forecast_value_f=70.0, forecast_generated_ts_ms=None)
    result = compute_probability(
        forecast=forecast,
        sigma_f=5.0,
        threshold_f=60.0,
        comparator=">=",
        sample_count=100,
        station_id="STATION",
        provenance={},
        price_yes=0.8,
        min_edge=0.02,
        max_uncertainty=0.2,
        bankroll_usd=1000.0,
        max_bet_usd=500.0,
        fractional_kelly=0.5,
        fees_pct=0.0,
        slippage_pct=0.0,
    )
    assert result.recommendation is not None
    assert result.recommendation.should_bet is True
    assert result.recommendation.contracts > 0
    assert result.recommendation.side == "YES"


def test_edge_below_threshold_no_bet() -> None:
    forecast = ForecastData(forecast_value_f=70.0, forecast_generated_ts_ms=None)
    result = compute_probability(
        forecast=forecast,
        sigma_f=5.0,
        threshold_f=69.0,
        comparator=">=",
        sample_count=100,
        station_id="STATION",
        provenance={},
        price_yes=0.57,
        min_edge=0.03,
        max_uncertainty=0.2,
        fees_pct=0.0,
        slippage_pct=0.0,
    )
    assert result.recommendation is not None
    assert result.recommendation.should_bet is False
    assert "EDGE_BELOW_MIN" in result.recommendation.reasons


def test_uncertainty_above_threshold_no_bet() -> None:
    forecast = ForecastData(forecast_value_f=70.0, forecast_generated_ts_ms=None)
    result = compute_probability(
        forecast=forecast,
        sigma_f=5.0,
        threshold_f=60.0,
        comparator=">=",
        sample_count=1,
        station_id="STATION",
        provenance={},
        price_yes=0.5,
        min_edge=0.02,
        max_uncertainty=0.12,
        fees_pct=0.0,
        slippage_pct=0.0,
    )
    assert result.recommendation is not None
    assert result.recommendation.should_bet is False
    assert "UNCERTAINTY_TOO_HIGH" in result.recommendation.reasons


def test_kelly_fraction_matches_formula() -> None:
    forecast = ForecastData(forecast_value_f=70.0, forecast_generated_ts_ms=None)
    result = compute_probability(
        forecast=forecast,
        sigma_f=5.0,
        threshold_f=68.0,
        comparator=">=",
        sample_count=100,
        station_id="STATION",
        provenance={},
        price_yes=0.4,
        min_edge=0.01,
        max_uncertainty=0.2,
        bankroll_usd=1000.0,
        max_bet_usd=10000.0,
        fractional_kelly=0.5,
        fees_pct=0.0,
        slippage_pct=0.0,
    )
    assert result.p_hat is not None
    assert result.recommendation is not None
    f_star = (result.p_hat - 0.4) / max(1.0 - 0.4, 1e-9)
    expected_bet = 1000.0 * 0.5 * max(f_star, 0.0)
    assert result.recommendation.bet_usd == pytest.approx(expected_bet, rel=1e-6)


def test_expected_profit_matches_edge_net() -> None:
    forecast = ForecastData(forecast_value_f=70.0, forecast_generated_ts_ms=None)
    result = compute_probability(
        forecast=forecast,
        sigma_f=5.0,
        threshold_f=60.0,
        comparator=">=",
        sample_count=100,
        station_id="STATION",
        provenance={},
        price_yes=0.8,
        min_edge=0.02,
        max_uncertainty=0.2,
        bankroll_usd=1000.0,
        max_bet_usd=500.0,
        fractional_kelly=0.5,
        fees_pct=0.0,
        slippage_pct=0.0,
    )
    assert result.p_hat is not None
    assert result.recommendation is not None
    edge_net = result.p_hat - 0.8
    expected_profit = result.recommendation.contracts * edge_net
    assert result.recommendation.expected_profit_usd == pytest.approx(expected_profit, rel=1e-6)
