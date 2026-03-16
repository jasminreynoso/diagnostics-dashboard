"""Plot helpers for diagnostics dashboard."""

from __future__ import annotations

from typing import Optional

import pandas as pd

PLOTLY_AVAILABLE = True
try:
    import plotly.express as px
    import plotly.graph_objects as go
except ImportError:  # pragma: no cover - exercised when plotly missing
    PLOTLY_AVAILABLE = False

    class go:  # type: ignore
        class Figure:
            pass


def plot_capacity_curves(df: pd.DataFrame, value_col: str, title: str) -> go.Figure:
    """Plot capacity curves (edge retention or slippage) by category."""
    if df.empty:
        return None
    if PLOTLY_AVAILABLE:
        fig = px.line(
            df,
            x="target_notional_usd",
            y=value_col,
            color="category",
            markers=True,
            title=title,
        )
        fig.update_layout(legend_title_text="Category")
        return fig
    return None


def plot_regime_frequency(df: pd.DataFrame) -> go.Figure:
    if df.empty:
        return None
    if PLOTLY_AVAILABLE:
        if "category" in df.columns:
            fig = px.bar(df, x="category", y="count", color="regime_flags", title="Regime Flags")
        else:
            fig = px.bar(df, x="regime_flags", y="count", title="Regime Flags")
        return fig
    return None


def plot_time_series_market(df: pd.DataFrame, market_ticker: str) -> go.Figure:
    if df.empty:
        return None
    subset = df[df.get("market_ticker") == market_ticker]
    if subset.empty:
        return None
    if PLOTLY_AVAILABLE:
        fig = go.Figure()
        if "liquidity_score" in subset.columns:
            fig.add_trace(go.Scatter(x=subset["ts_ms"], y=subset["liquidity_score"], name="Liquidity"))
        if "slippage_pct" in subset.columns:
            fig.add_trace(go.Scatter(x=subset["ts_ms"], y=subset["slippage_pct"], name="Slippage"))
        if "edge_retention_estimate" in subset.columns:
            fig.add_trace(
                go.Scatter(x=subset["ts_ms"], y=subset["edge_retention_estimate"], name="Edge Retention")
            )
        fig.update_layout(title=f"Time Series: {market_ticker}", xaxis_title="ts_ms")
        return fig
    return None
