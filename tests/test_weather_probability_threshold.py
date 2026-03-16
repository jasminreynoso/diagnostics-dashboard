from odds.weather.model import compute_probability
from odds.weather.types import ForecastData


def test_weather_probability_threshold() -> None:
    forecast = ForecastData(forecast_value_f=70.0, forecast_generated_ts_ms=None)
    high = compute_probability(forecast, 5.0, 60.0, ">=", 10, "STATION", {})
    low = compute_probability(forecast, 5.0, 80.0, ">=", 10, "STATION", {})
    assert high.p_hat is not None
    assert low.p_hat is not None
    assert high.p_hat > low.p_hat
