from odds.weather.nws_client import NWSClient


class DummyResponse:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200
        self.headers = {}

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_nws_client_mock(monkeypatch) -> None:
    points_payload = {"properties": {"forecast": "https://api.weather.gov/forecast"}}
    forecast_payload = {
        "properties": {
            "periods": [
                {
                    "startTime": "2026-02-19T06:00:00-05:00",
                    "isDaytime": True,
                    "temperature": 62,
                },
                {
                    "startTime": "2026-02-19T18:00:00-05:00",
                    "isDaytime": False,
                    "temperature": 45,
                },
            ]
        }
    }

    def fake_get(url, timeout=10.0):
        if "points" in url:
            return DummyResponse(points_payload)
        return DummyResponse(forecast_payload)

    client = NWSClient(user_agent="test-agent")
    monkeypatch.setattr(client.session, "get", fake_get)

    high = client.get_daily_high_forecast(40.0, -74.0, "2026-02-19")
    low = client.get_daily_low_forecast(40.0, -74.0, "2026-02-19")

    assert high.forecast_value_f == 62.0
    assert low.forecast_value_f == 45.0
