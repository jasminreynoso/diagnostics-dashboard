"""Data utilities for odds + recommendation dashboard tab."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Optional, Tuple

import pandas as pd

from odds.weather.service import WeatherOddsService
from odds.weather.types import WeatherMarketSpec

PriceResult = Tuple[Optional[float], Optional[float], list[str]]


@dataclass(frozen=True)
class OddsSizingInputs:
    bankroll_usd: float
    max_bet_usd: float
    fractional_kelly: float
    min_edge: float
    max_uncertainty: float
    fees_pct: float
    slippage_pct: float


def parse_ticker_lines(text: str) -> list[str]:
    tickers: list[str] = []
    for line in text.splitlines():
        value = line.strip()
        if value and value not in tickers:
            tickers.append(value)
    return tickers


def build_manual_spec(
    label: str,
    lat: float,
    lon: float,
    date: str,
    threshold_f: float,
    temp_type: str,
    comparator: str,
) -> WeatherMarketSpec:
    return WeatherMarketSpec(
        location_name=label,
        lat=lat,
        lon=lon,
        date=date,
        temp_type=temp_type,
        comparator=comparator,
        threshold_f=threshold_f,
    )


def build_odds_table(
    tickers: Iterable[str],
    spec_provider: Callable[[str], WeatherMarketSpec],
    price_provider: Callable[[str], PriceResult],
    service: WeatherOddsService,
    sizing: OddsSizingInputs,
) -> pd.DataFrame:
    rows = []
    for ticker in tickers:
        try:
            spec = spec_provider(ticker)
        except Exception as exc:
            rows.append(
                {
                    "ticker": ticker,
                    "error": str(exc),
                    "should_bet": False,
                }
            )
            continue

        price_yes, price_no, price_reasons = price_provider(ticker)
        result = service.compute(
            spec,
            price_yes=price_yes,
            price_no=price_no,
            bankroll_usd=sizing.bankroll_usd,
            max_bet_usd=sizing.max_bet_usd,
            fractional_kelly=sizing.fractional_kelly,
            min_edge=sizing.min_edge,
            max_uncertainty=sizing.max_uncertainty,
            fees_pct=sizing.fees_pct,
            slippage_pct=sizing.slippage_pct,
        )
        rec = result.recommendation
        rows.append(
            {
                "ticker": ticker,
                "p_hat": result.p_hat,
                "uncertainty": result.uncertainty,
                "price_yes": price_yes,
                "price_no": price_no,
                "price_used": rec.price_used if rec else None,
                "edge_gross": rec.edge_gross if rec else None,
                "edge_net": rec.edge_net if rec else None,
                "should_bet": rec.should_bet if rec else False,
                "side": rec.side if rec else None,
                "bet_usd": rec.bet_usd if rec else 0.0,
                "contracts": rec.contracts if rec else 0,
                "expected_profit_usd": rec.expected_profit_usd if rec else 0.0,
                "expected_roi_on_stake": rec.expected_roi_on_stake if rec else 0.0,
                "reasons": rec.reasons if rec else [],
                "price_reasons": price_reasons,
                "error": None,
            }
        )

    return pd.DataFrame(rows)
