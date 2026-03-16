"""Streamlit dashboard for scalability diagnostics outputs."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent))

from dashboard.components import highlight_verdict, warning_missing
from dashboard.data import CSV_NAMES, discover_tickers, load_csvs, load_shadow_jsonl
from dashboard.drift import compute_drift_report
from dashboard.odds_tab_data import OddsSizingInputs, build_manual_spec, build_odds_table, parse_ticker_lines
from dashboard.plots import (
    PLOTLY_AVAILABLE,
    plot_capacity_curves,
    plot_regime_frequency,
    plot_time_series_market,
)
from odds.kalshi_pricing import compute_market_prices, get_orderbook, kalshi_credentials_available
from odds.weather.market_parser import parse_market_spec
from odds.weather.nws_client import NWSClient
from odds.weather.noaa_cdo_client import NOAACDOClient
from odds.weather.service import WeatherOddsService


st.set_page_config(page_title="Capacity & Risk Console", layout="wide")


def _missing_files(out_dir: str, loaded: Dict[str, pd.DataFrame]) -> List[str]:
    missing = []
    for name in CSV_NAMES:
        parquet = Path(out_dir) / f"{name}.parquet"
        csv = Path(out_dir) / f"{name}.csv"
        if name not in loaded and not parquet.exists() and not csv.exists():
            missing.append(name)
    return missing


def _deployable_by_regime(capacity_by_regime: pd.DataFrame) -> pd.DataFrame:
    if capacity_by_regime.empty:
        return pd.DataFrame()
    normal = capacity_by_regime[capacity_by_regime["regime_bucket"] == "NORMAL"]
    stress = capacity_by_regime[capacity_by_regime["regime_bucket"] != "NORMAL"]

    normal_agg = (
        normal.groupby("category", as_index=False)
        .agg(
            deployable_capital_70_normal=("deployable_capital_70", "max"),
            deployable_capital_p25_normal=("deployable_capital_p25", "max"),
        )
    )
    stress_agg = (
        stress.groupby("category", as_index=False)
        .agg(
            deployable_capital_70_stress=("deployable_capital_70", "min"),
            deployable_capital_p25_stress=("deployable_capital_p25", "min"),
        )
    )
    return normal_agg.merge(stress_agg, on="category", how="outer")


def _build_scoreboard(
    category_summary: pd.DataFrame,
    deployable: pd.DataFrame,
    convexity: pd.DataFrame,
    macro: pd.DataFrame,
    slippage: pd.DataFrame,
    retention: pd.DataFrame,
    capacity_by_regime: pd.DataFrame,
) -> pd.DataFrame:
    if category_summary.empty:
        return pd.DataFrame()

    score = category_summary.copy()
    if "category" not in score.columns:
        return pd.DataFrame()

    if not deployable.empty:
        score = score.merge(
            deployable,
            on="category",
            how="left",
        )

    if convexity.empty and not slippage.empty:
        slip_25 = slippage[slippage["target_notional_usd"] == 25_000].rename(
            columns={"median_slippage": "slip_25"}
        )
        slip_50 = slippage[slippage["target_notional_usd"] == 50_000].rename(
            columns={"median_slippage": "slip_50"}
        )
        slip_100 = slippage[slippage["target_notional_usd"] == 100_000].rename(
            columns={"median_slippage": "slip_100"}
        )
        convexity = slip_25.merge(slip_50[["category", "slip_50"]], on="category", how="left").merge(
            slip_100[["category", "slip_100"]], on="category", how="left"
        )
        convexity["scaling_convexity"] = (convexity["slip_100"] - convexity["slip_50"]) - (
            convexity["slip_50"] - convexity["slip_25"]
        )
        convexity = convexity[["category", "scaling_convexity"]]

    if not convexity.empty:
        score = score.merge(convexity, on="category", how="left")

    if not macro.empty:
        score = score.merge(macro, on="category", how="left")

    deployable_regime = _deployable_by_regime(capacity_by_regime)
    if not deployable_regime.empty:
        score = score.merge(deployable_regime, on="category", how="left")

    rename_map = {
        "deployable_capital_70": "DeployableCap70_Median",
        "deployable_capital_60": "DeployableCap60_Median",
        "deployable_capital_p25": "DeployableCap70_P25",
        "deployable_capital_70_normal": "DeployableCap70_Median_Normal",
        "deployable_capital_70_stress": "DeployableCap70_Median_Stress",
        "deployable_capital_p25_normal": "DeployableCap70_P25_Normal",
        "deployable_capital_p25_stress": "DeployableCap70_P25_Stress",
        "median_liquidity": "Median Liquidity",
        "median_slippage_50k": "Slippage@50k",
        "median_edge_retention": "EdgeRet@50k",
        "macro_window_pct": "MacroBlockRate",
        "scaling_convexity": "Scaling Convexity",
    }
    score = score.rename(columns=rename_map)

    if not slippage.empty:
        slip_50 = slippage[slippage["target_notional_usd"] == 50_000].rename(
            columns={"median_slippage": "Slippage@50k"}
        )
        slip_100 = slippage[slippage["target_notional_usd"] == 100_000].rename(
            columns={"median_slippage": "Slippage@100k"}
        )
        score = score.merge(slip_50[["category", "Slippage@50k"]], on="category", how="left")
        score = score.merge(slip_100[["category", "Slippage@100k"]], on="category", how="left")

    if not retention.empty:
        ret_50 = retention[retention["target_notional_usd"] == 50_000].rename(
            columns={"median_edge_retention": "EdgeRet@50k"}
        )
        score = score.merge(ret_50[["category", "EdgeRet@50k"]], on="category", how="left")

    verdict = []
    for _, row in score.iterrows():
        pass_rate = row.get("pass_rate", 0.0)
        liquidity_ok = row.get("Median Liquidity", 0) >= 65
        slip_ok = row.get("Slippage@50k", 1.0) <= 0.005
        edge_ok = row.get("EdgeRet@50k", 0.0) >= 0.70
        verdict.append("PASS" if pass_rate >= 0.70 and liquidity_ok and slip_ok and edge_ok else "FAIL")
    score["Verdict"] = verdict
    return score


def _compute_deployable_by_regime(capacity_by_regime: pd.DataFrame) -> pd.DataFrame:
    if capacity_by_regime.empty:
        return pd.DataFrame()
    subset = capacity_by_regime[[
        "category",
        "regime_bucket",
        "deployable_capital_70",
        "deployable_capital_60",
        "deployable_capital_p25",
    ]].drop_duplicates()
    return subset


def _env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    return float(value) if value is not None else default


@st.cache_data(ttl=15, show_spinner=False)
def _cached_prices(ticker: str) -> tuple[Optional[float], Optional[float], list[str]]:
    if not kalshi_credentials_available():
        return None, None, ["PRICE_MISSING"]
    try:
        orderbook = get_orderbook(ticker)
        prices = compute_market_prices(orderbook)
        return prices.price_yes, prices.price_no, prices.reasons
    except Exception:
        return None, None, ["PRICE_MISSING"]


st.title("Capacity & Risk Console")

out_dir = st.sidebar.text_input("out_dir", value=os.getenv("DASH_OUT_DIR", "./out"))
shadow_path = st.sidebar.text_input(
    "shadow log", value=os.getenv("DASH_SHADOW_LOG", "./shadow.jsonl")
)
regime_filter = st.sidebar.selectbox(
    "Regime", options=["ALL", "NORMAL", "STRESS"], index=0
)
size_selector = st.sidebar.selectbox(
    "Size", options=[10_000, 25_000, 50_000, 100_000], index=2
)

sample_every = st.sidebar.slider("Shadow sample every N lines", 1, 100, 1)
last_lines = st.sidebar.number_input("Shadow tail lines (0=all)", min_value=0, value=0)

st.sidebar.markdown("---")
st.sidebar.subheader("Discover tickers")
disc_query = st.sidebar.text_input("Query", value="")
disc_status = st.sidebar.selectbox("Status", options=["open", "closed", "all"], index=0)
disc_limit = st.sidebar.number_input("Limit", min_value=1, max_value=5000, value=500)
disc_search = st.sidebar.button("Search tickers")

if disc_search:
    results = discover_tickers(
        query=disc_query,
        status=None if disc_status == "all" else disc_status,
        limit_total=int(disc_limit),
    )
    st.session_state["ticker_search_results"] = results

results = st.session_state.get("ticker_search_results")
selected_ticker = None
if isinstance(results, pd.DataFrame) and not results.empty:
    options = [f"{row['ticker']} | {row['title']}" for _, row in results.iterrows()]
    selected = st.sidebar.selectbox("Select ticker", options=options)
    selected_ticker = selected.split(" | ", 1)[0] if selected else None
    st.sidebar.write(f"Selected ticker: {selected_ticker}")


data = load_csvs(out_dir)
warning_missing(_missing_files(out_dir, data))

shadow_df = pd.DataFrame()
if Path(shadow_path).exists():
    tail = None if last_lines == 0 else int(last_lines)
    shadow_df = load_shadow_jsonl(shadow_path, sample_every=sample_every, tail_lines=tail)

categories = []
if "category_summary" in data:
    categories = sorted(data["category_summary"]["category"].dropna().unique())

category_filter = st.sidebar.multiselect("Categories", options=categories, default=categories)

market_options = []
if "deployable_capital_by_market" in data:
    market_options = sorted(data["deployable_capital_by_market"]["market_ticker"].dropna().unique())
market_filter = st.sidebar.selectbox("Market", options=[""] + market_options)


score_tab, curves_tab, regime_tab, drill_tab, cluster_tab, odds_tab, drift_tab = st.tabs(
    [
        "Scoreboard",
        "Capacity Curves",
        "Regime & Macro",
        "Market Drilldown",
        "Cluster Risk",
        "Odds + Recommendation",
        "Drift / Diff",
    ]
)

with score_tab:
    category_summary = data.get("category_summary", pd.DataFrame())
    deployable = data.get("deployable_capital_by_category", pd.DataFrame())
    convexity = data.get("scaling_convexity_by_category", pd.DataFrame())
    macro = data.get("macro_window_block_stats", pd.DataFrame())
    slippage = data.get("slippage_curves", pd.DataFrame())
    retention = data.get("edge_retention_by_size", pd.DataFrame())
    cap_by_regime = data.get("capacity_by_regime", pd.DataFrame())
    scoreboard = _build_scoreboard(
        category_summary, deployable, convexity, macro, slippage, retention, cap_by_regime
    )
    if category_filter:
        scoreboard = scoreboard[scoreboard["category"].isin(category_filter)]
    if not scoreboard.empty:
        try:
            st.dataframe(scoreboard.style.apply(highlight_verdict, axis=1), use_container_width=True)
        except Exception:
            st.dataframe(scoreboard, use_container_width=True)
    else:
        st.info("Scoreboard data not available.")

with curves_tab:
    slippage = data.get("slippage_curves", pd.DataFrame())
    retention = data.get("edge_retention_by_size", pd.DataFrame())
    cap_by_regime = data.get("capacity_by_regime", pd.DataFrame())

    if not cap_by_regime.empty:
        regime_map = {
            "ALL": cap_by_regime,
            "NORMAL": cap_by_regime[cap_by_regime["regime_bucket"] == "NORMAL"],
            "STRESS": cap_by_regime[cap_by_regime["regime_bucket"] != "NORMAL"],
        }
        filtered = regime_map.get(regime_filter, cap_by_regime)
        if category_filter:
            filtered = filtered[filtered["category"].isin(category_filter)]
        fig_ret = plot_capacity_curves(filtered, "median_edge_retention", "Edge Retention vs Size")
        fig_slip = plot_capacity_curves(filtered, "median_slippage", "Slippage vs Size")
        if PLOTLY_AVAILABLE and fig_ret is not None:
            st.plotly_chart(fig_ret, use_container_width=True)
            st.plotly_chart(fig_slip, use_container_width=True)
        else:
            st.info("Plotting library missing; showing data tables.")
            st.dataframe(filtered, use_container_width=True)
    elif not retention.empty:
        if category_filter:
            retention = retention[retention["category"].isin(category_filter)]
        fig_ret = plot_capacity_curves(retention, "median_edge_retention", "Edge Retention vs Size")
        if PLOTLY_AVAILABLE and fig_ret is not None:
            st.plotly_chart(fig_ret, use_container_width=True)
        else:
            st.dataframe(retention, use_container_width=True)
        if not slippage.empty:
            slippage = slippage[slippage["category"].isin(category_filter)]
            fig_slip = plot_capacity_curves(slippage, "median_slippage", "Slippage vs Size")
            if PLOTLY_AVAILABLE and fig_slip is not None:
                st.plotly_chart(fig_slip, use_container_width=True)
            else:
                st.dataframe(slippage, use_container_width=True)
    else:
        st.info("Capacity curve data not available.")

with regime_tab:
    regime = data.get("regime_penalty_frequency", pd.DataFrame())
    fig_regime = plot_regime_frequency(regime)
    if PLOTLY_AVAILABLE and fig_regime is not None:
        st.plotly_chart(fig_regime, use_container_width=True)
    else:
        st.dataframe(regime, use_container_width=True)
    macro = data.get("macro_window_block_stats", pd.DataFrame())
    if not macro.empty:
        st.dataframe(macro, use_container_width=True)
    if not shadow_df.empty:
        shadow_df["date"] = pd.to_datetime(shadow_df["ts_ms"], unit="ms").dt.date
        trend = shadow_df.groupby("date", as_index=False).agg(
            macro_window_share=("is_in_no_trade_window", "mean"),
            avg_liquidity=("liquidity_score", "mean"),
        )
        st.line_chart(trend.set_index("date"))

with drill_tab:
    if shadow_df.empty:
        st.info("Shadow log not available for drilldown.")
    else:
        if market_filter:
            fig_ts = plot_time_series_market(shadow_df, market_filter)
            if PLOTLY_AVAILABLE and fig_ts is not None:
                st.plotly_chart(fig_ts, use_container_width=True)
            else:
                st.dataframe(
                    shadow_df[shadow_df["market_ticker"] == market_filter],
                    use_container_width=True,
                )
            if "block_reason" in shadow_df.columns:
                exploded = shadow_df[shadow_df["market_ticker"] == market_filter].explode("block_reason")
                reasons = (
                    exploded.groupby("block_reason", as_index=False)
                    .size()
                    .rename(columns={"size": "count"})
                )
                st.bar_chart(reasons.set_index("block_reason"))
            recent = shadow_df[shadow_df["market_ticker"] == market_filter].tail(20)
            if not recent.empty:
                st.dataframe(
                    recent[[
                        "ts_ms",
                        "would_block",
                        "block_reason",
                        "size_adjustment_if_enabled",
                        "target_notional_usd",
                    ]],
                    use_container_width=True,
                )
        else:
            st.info("Select a market for drilldown.")

with cluster_tab:
    clusters = data.get("cluster_exposure_summary", pd.DataFrame())
    if not clusters.empty:
        st.dataframe(clusters.sort_values("max_exposure_frac", ascending=False), use_container_width=True)
    if not shadow_df.empty and "cluster_id" in shadow_df.columns:
        breach = (
            shadow_df.groupby("cluster_id", as_index=False)
            .agg(breach_rate=("would_block", "mean"), observations=("cluster_id", "count"))
            .sort_values("breach_rate", ascending=False)
        )
        st.dataframe(breach, use_container_width=True)

with odds_tab:
    st.subheader("Odds + Recommendation")
    st.caption("Read-only pricing with deterministic recommendation sizing.")

    manual_mode = st.checkbox("Manual Spec Mode", value=False)
    ticker_text = st.text_area("Tickers (one per line)", value="")
    selected = st.multiselect("Select tickers from CSV", options=market_options, default=[])
    typed = parse_ticker_lines(ticker_text)
    tickers = typed + [t for t in selected if t not in typed]

    col1, col2, col3 = st.columns(3)
    with col1:
        bankroll_usd = st.number_input(
            "Bankroll USD",
            value=_env_float("BANKROLL_USD_DEFAULT", 5000.0),
            min_value=0.0,
        )
        max_bet_usd = st.number_input(
            "Max Bet USD",
            value=_env_float("MAX_BET_USD_DEFAULT", 500.0),
            min_value=0.0,
        )
    with col2:
        fractional_kelly = st.number_input(
            "Fractional Kelly",
            value=_env_float("FRACTIONAL_KELLY_DEFAULT", 0.5),
            min_value=0.0,
        )
        min_edge = st.number_input(
            "Min Edge",
            value=_env_float("MIN_EDGE_DEFAULT", 0.025),
            min_value=0.0,
        )
    with col3:
        max_uncertainty = st.number_input(
            "Max Uncertainty",
            value=_env_float("MAX_UNCERTAINTY_DEFAULT", 0.12),
            min_value=0.0,
        )

    fees_pct = _env_float("DEFAULT_FEES_PCT", 0.001)
    slippage_pct = _env_float("DEFAULT_SLIPPAGE_PCT", 0.001)

    manual_spec = None
    if manual_mode:
        mcol1, mcol2, mcol3 = st.columns(3)
        with mcol1:
            manual_lat = st.number_input("Lat", value=40.71)
            manual_lon = st.number_input("Lon", value=-74.0)
        with mcol2:
            manual_date = st.text_input("Date (YYYY-MM-DD)", value="2024-01-01")
            manual_threshold = st.number_input("Threshold F", value=60.0)
        with mcol3:
            manual_type = st.selectbox("Type", options=["HIGH", "LOW"], index=0)
            manual_comparator = st.selectbox("Comparator", options=[">=", "<="], index=0)
        manual_spec = (manual_lat, manual_lon, manual_date, manual_threshold, manual_type, manual_comparator)

    if st.button("Compute odds for tickers"):
        if not tickers:
            st.info("Provide at least one ticker.")
        else:
            sizing = OddsSizingInputs(
                bankroll_usd=bankroll_usd,
                max_bet_usd=max_bet_usd,
                fractional_kelly=fractional_kelly,
                min_edge=min_edge,
                max_uncertainty=max_uncertainty,
                fees_pct=fees_pct,
                slippage_pct=slippage_pct,
            )

            service = WeatherOddsService(NWSClient(), NOAACDOClient())

            if manual_spec:
                lat, lon, date, threshold, temp_type, comparator = manual_spec
                spec_provider = lambda t: build_manual_spec(
                    t, lat, lon, date, threshold, temp_type, comparator
                )
            else:
                spec_provider = lambda t: parse_market_spec(ticker=t)

            price_provider = lambda t: _cached_prices(t)

            table = build_odds_table(
                tickers=tickers,
                spec_provider=spec_provider,
                price_provider=price_provider,
                service=service,
                sizing=sizing,
            )

            if table.empty:
                st.info("No results.")
            else:
                def _style_rows(row: pd.Series) -> list[str]:
                    color = ""
                    edge_net = row.get("edge_net")
                    uncertainty = row.get("uncertainty")
                    should_bet = bool(row.get("should_bet"))
                    if edge_net is not None and edge_net < 0:
                        color = "background-color: #f8d7da"
                    elif uncertainty is not None and uncertainty > max_uncertainty:
                        color = "background-color: #fff3cd"
                    elif should_bet:
                        color = "background-color: #dff0d8"
                    return [color for _ in row]

                try:
                    st.dataframe(
                        table.style.apply(_style_rows, axis=1),
                        use_container_width=True,
                    )
                except Exception:
                    st.dataframe(table, use_container_width=True)

with drift_tab:
    prev_dir = st.sidebar.text_input("previous_out_dir", value=os.getenv("DASH_PREV_OUT_DIR", ""))
    if prev_dir:
        prev_data = load_csvs(prev_dir)
        current = data.get("category_summary", pd.DataFrame())
        previous = prev_data.get("category_summary", pd.DataFrame())
        if not current.empty and not previous.empty:
            def _build_drift_input(loaded: Dict[str, pd.DataFrame]) -> pd.DataFrame:
                summary = loaded.get("category_summary", pd.DataFrame())
                deployable = loaded.get("capacity_by_regime", pd.DataFrame())
                retention = loaded.get("edge_retention_by_size", pd.DataFrame())
                clusters = loaded.get("cluster_exposure_summary", pd.DataFrame())

                if summary.empty:
                    return pd.DataFrame()

                drift_df = summary[["category", "median_liquidity"]].rename(
                    columns={"median_liquidity": "liquidity_median"}
                )
                if not retention.empty:
                    ret_50 = retention[retention["target_notional_usd"] == 50_000].rename(
                        columns={"median_edge_retention": "retention_50k"}
                    )
                    drift_df = drift_df.merge(ret_50[["category", "retention_50k"]], on="category", how="left")

                if not deployable.empty:
                    normal = deployable[deployable["regime_bucket"] == "NORMAL"]
                    stress = deployable[deployable["regime_bucket"] != "NORMAL"]
                    normal_cap = normal.groupby("category", as_index=False).agg(
                        deployable_capital_normal=("deployable_capital_70", "max"),
                        normal_count=("obs_count", "sum"),
                    )
                    stress_cap = stress.groupby("category", as_index=False).agg(
                        deployable_capital_stress=("deployable_capital_70", "min"),
                        stress_count=("obs_count", "sum"),
                    )
                    drift_df = drift_df.merge(normal_cap, on="category", how="left").merge(
                        stress_cap, on="category", how="left"
                    )
                    total = (drift_df["normal_count"].fillna(0) + drift_df["stress_count"].fillna(0))
                    drift_df["stress_time_share"] = drift_df["stress_count"].fillna(0) / total.replace(0, pd.NA)

                if not clusters.empty:
                    top_cluster = clusters.groupby("cluster_id", as_index=False).agg(
                        top_cluster_concentration=("max_exposure_frac", "max")
                    )
                    top_value = float(top_cluster["top_cluster_concentration"].max()) if not top_cluster.empty else 0.0
                    drift_df["top_cluster_concentration"] = top_value

                drift_df["deployable_capital_70"] = drift_df.get("deployable_capital_normal", 0.0)
                return drift_df

            drift = compute_drift_report(_build_drift_input(data), _build_drift_input(prev_data))
            st.dataframe(drift, use_container_width=True)
        else:
            st.info("Drift requires category_summary in both runs.")
    else:
        st.info("Provide previous_out_dir for drift.")
