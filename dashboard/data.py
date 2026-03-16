"""Data loading utilities for diagnostics dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd
import streamlit as st

from kalshi_tools.ticker_finder import TickerFinder

CSV_NAMES = [
    "category_summary",
    "deployable_capital_by_category",
    "deployable_capital_by_market",
    "capacity_by_regime",
    "scaling_convexity_by_category",
    "macro_window_block_stats",
    "regime_penalty_frequency",
    "cluster_exposure_summary",
    "slippage_curves",
    "edge_retention_by_size",
]


def _load_file(path: Path) -> Optional[pd.DataFrame]:
    if not path.exists():
        return None
    if path.suffix == ".parquet":
        try:
            return pd.read_parquet(path)
        except Exception:
            return None
    return pd.read_csv(path)


@st.cache_data(show_spinner=False)
def load_csvs(out_dir: str) -> Dict[str, pd.DataFrame]:
    """Load available outputs from an out_dir, preferring parquet."""
    base = Path(out_dir)
    outputs: Dict[str, pd.DataFrame] = {}
    for name in CSV_NAMES:
        parquet_path = base / f"{name}.parquet"
        csv_path = base / f"{name}.csv"
        df = None
        if parquet_path.exists():
            df = _load_file(parquet_path)
        if df is None and csv_path.exists():
            df = _load_file(csv_path)
        if df is not None:
            outputs[name] = df
    return outputs


def _iter_jsonl(path: Path) -> Iterable[dict]:
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


@st.cache_data(show_spinner=False)
def load_shadow_jsonl(
    path: str,
    sample_every: int = 1,
    tail_lines: Optional[int] = None,
) -> pd.DataFrame:
    """Load shadow logs with optional sampling.

    sample_every: read every Nth line.
    tail_lines: if set, keep only last N lines.
    """
    file_path = Path(path)
    if not file_path.exists():
        return pd.DataFrame()

    entries: List[dict] = []
    if tail_lines is not None:
        lines = file_path.read_text(encoding="utf-8").splitlines()
        lines = lines[-tail_lines:]
        for idx, line in enumerate(lines):
            if idx % sample_every == 0 and line.strip():
                entries.append(json.loads(line))
    else:
        for idx, entry in enumerate(_iter_jsonl(file_path)):
            if idx % sample_every == 0:
                entries.append(entry)

    return pd.DataFrame(entries)


def validate_required_columns(df: pd.DataFrame, required_cols: List[str]) -> Tuple[bool, List[str]]:
    """Validate required columns and return missing list."""
    missing = [col for col in required_cols if col not in df.columns]
    return len(missing) == 0, missing


@st.cache_data(ttl=30, show_spinner=False)
def discover_tickers(
    query: str,
    status: str = "open",
    limit_total: int = 500,
    series_ticker: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    must_include: Optional[List[str]] = None,
    must_exclude: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Discover candidate tickers using public Kalshi endpoints."""
    finder = TickerFinder()
    return finder.find_markets(
        query=query,
        status=status,
        limit_total=limit_total,
        series_ticker=series_ticker,
        start_date=start_date,
        end_date=end_date,
        must_include=must_include,
        must_exclude=must_exclude,
    )
