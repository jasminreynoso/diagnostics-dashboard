import pandas as pd

import kalshi_tools.cli as cli


def test_cli_find_tickers_smoke(monkeypatch, tmp_path) -> None:
    def fake_find_markets(self, **kwargs):
        return pd.DataFrame(
            [
                {
                    "ticker": "TEST1",
                    "title": "Test Market",
                    "close_time": "2026-01-01T00:00:00Z",
                }
            ]
        )

    monkeypatch.setattr(cli.TickerFinder, "find_markets", fake_find_markets)
    out_path = tmp_path / "tickers.csv"
    cli.main(["find", "--query", "test", "--out", str(out_path)])
    assert out_path.exists()
