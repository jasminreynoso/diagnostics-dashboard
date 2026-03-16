from kalshi_tools.ticker_finder import TickerFinder


class DummyClient:
    def __init__(self, markets):
        self._markets = markets

    def iter_markets(self, **kwargs):
        yield from self._markets


def test_filters_query_and_date() -> None:
    markets = [
        {
            "ticker": "WX_NYC_2026_60",
            "title": "NYC High >= 60F 2026-02-19",
            "status": "open",
            "close_time": "2026-02-19T22:00:00Z",
            "series_ticker": "WX",
        },
        {
            "ticker": "WX_LAX_2026_70",
            "title": "LAX High >= 70F 2026-02-19",
            "status": "open",
            "close_time": "2026-02-19T22:00:00Z",
            "series_ticker": "WX",
        },
        {
            "ticker": "ECO_GDP_2025",
            "title": "GDP Release Q1 2025",
            "status": "open",
            "close_time": "2025-04-01T10:00:00Z",
            "series_ticker": "ECO",
        },
    ]
    finder = TickerFinder(client=DummyClient(markets))
    df = finder.find_markets(
        query="NYC 60",
        status="open",
        must_include=["NYC"],
        must_exclude=["GDP"],
        start_date="2026-02-19T00:00:00Z",
        end_date="2026-02-20T00:00:00Z",
    )
    assert len(df) == 1
    assert df.iloc[0]["ticker"] == "WX_NYC_2026_60"


def test_date_filter_excludes_outside_range() -> None:
    markets = [
        {
            "ticker": "WX_SEA_2024_50",
            "title": "SEA Low <= 50F 2024-01-10",
            "status": "open",
            "close_time": "2024-01-10T22:00:00Z",
        }
    ]
    finder = TickerFinder(client=DummyClient(markets))
    df = finder.find_markets(
        query="SEA",
        status="open",
        start_date="2024-01-11T00:00:00Z",
        end_date="2024-01-12T00:00:00Z",
    )
    assert df.empty
