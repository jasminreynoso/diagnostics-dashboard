from odds.weather.noaa_cdo_client import NOAACDOClient


class DummyResponse:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200
        self.headers = {}

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


def test_noaa_cdo_client_mock(monkeypatch, tmp_path) -> None:
    payload = {
        "results": [
            {"date": "2026-02-19", "datatype": "TMAX", "value": 65},
            {"date": "2026-02-20", "datatype": "TMAX", "value": 64},
        ],
        "metadata": {"resultset": {"count": 2}},
    }

    def fake_get(url, params=None, timeout=10.0):
        return DummyResponse(payload)

    client = NOAACDOClient(token="token", cache_db_path=str(tmp_path / "cache.db"))
    monkeypatch.setattr(client.session, "get", fake_get)

    df = client.fetch_daily_temps("GHCND:TEST", "2026-02-19", "2026-02-20", "TMAX")
    assert df.iloc[0]["value_f"] == 65.0
    assert df.iloc[1]["value_f"] == 64.0
