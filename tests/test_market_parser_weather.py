import pytest

from odds.weather.market_parser import parse_market_spec


def test_market_parser_weather_title() -> None:
    spec = parse_market_spec(title="NYC HIGH >= 60F 2026-02-19")
    assert spec.location_name == "NYC"
    assert spec.temp_type == "HIGH"
    assert spec.threshold_f == 60.0
    assert spec.date == "2026-02-19"


def test_market_parser_requires_explicit() -> None:
    with pytest.raises(ValueError):
        parse_market_spec(title="UNKNOWN MARKET")
