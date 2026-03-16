import pandas as pd

from odds.weather.calibrator import SeasonalSigmaCalibrator
from odds.weather.noaa_cdo_client import NOAACDOClient


class DummyClient(NOAACDOClient):
    def __init__(self):
        pass

    def fetch_daily_temps(self, station_id, start_date, end_date, datatypeid):
        values = [50.0, 52.0, 48.0, 51.0]
        return pd.DataFrame({"date": ["2020-01-01"] * len(values), "value_f": values})


def test_calibrator_seasonal_sigma() -> None:
    calibrator = SeasonalSigmaCalibrator(DummyClient(), seasonal_window_days=1, history_years=2)
    stats = calibrator.calibrate("GHCND:TEST", "2026-02-19", "HIGH")
    assert stats.sigma_f > 0
    assert stats.sample_count > 0
