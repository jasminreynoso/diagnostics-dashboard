"""SQLite storage for diagnostics baselines and rolling features."""

from __future__ import annotations

import sqlite3
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd


class DiagnosticsStorage:
    """SQLite-backed storage for diagnostics metrics and baselines."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._configure()
        self.init_db()

    def _configure(self) -> None:
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA temp_store=MEMORY")
        self.conn.execute("PRAGMA foreign_keys=ON")

    def init_db(self) -> None:
        """Create tables if they do not exist."""
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orderbook_metrics (
                market_ticker TEXT NOT NULL,
                category TEXT NOT NULL,
                ts_ms INTEGER NOT NULL,
                mid_yes_cents REAL,
                spread_yes_cents REAL,
                depth_band_usd REAL,
                depth_top3_usd REAL,
                trade_intensity REAL,
                PRIMARY KEY (market_ticker, ts_ms)
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS regime_baselines (
                market_ticker TEXT NOT NULL,
                asof_ts_ms INTEGER NOT NULL,
                spread_p50 REAL,
                spread_p80 REAL,
                spread_p95 REAL,
                depth_p20 REAL,
                depth_p50 REAL,
                depth_p80 REAL,
                depth_p95 REAL,
                vol_30s_mean REAL,
                vol_30s_std REAL,
                sample_count INTEGER,
                PRIMARY KEY (market_ticker, asof_ts_ms)
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feature_cache (
                market_ticker TEXT PRIMARY KEY,
                last_ts_ms INTEGER,
                ewma_mid REAL,
                ewma_var REAL,
                last_mid REAL,
                last_spread REAL,
                last_depth REAL
            )
            """
        )
        self.conn.commit()

    def insert_orderbook_metrics(self, rows: List[Dict[str, Any]]) -> int:
        """Insert metrics rows, ignoring duplicates by primary key."""
        if not rows:
            return 0
        cursor = self.conn.executemany(
            """
            INSERT OR IGNORE INTO orderbook_metrics (
                market_ticker, category, ts_ms, mid_yes_cents, spread_yes_cents,
                depth_band_usd, depth_top3_usd, trade_intensity
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    row["market_ticker"],
                    row["category"],
                    row["ts_ms"],
                    row.get("mid_yes_cents"),
                    row.get("spread_yes_cents"),
                    row.get("depth_band_usd"),
                    row.get("depth_top3_usd"),
                    row.get("trade_intensity"),
                )
                for row in rows
            ],
        )
        self.conn.commit()
        return cursor.rowcount

    def upsert_regime_baseline(self, row: Dict[str, Any]) -> None:
        """Upsert a regime baseline row."""
        self.conn.execute(
            """
            INSERT INTO regime_baselines (
                market_ticker, asof_ts_ms, spread_p50, spread_p80, spread_p95,
                depth_p20, depth_p50, depth_p80, depth_p95,
                vol_30s_mean, vol_30s_std, sample_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(market_ticker, asof_ts_ms) DO UPDATE SET
                spread_p50=excluded.spread_p50,
                spread_p80=excluded.spread_p80,
                spread_p95=excluded.spread_p95,
                depth_p20=excluded.depth_p20,
                depth_p50=excluded.depth_p50,
                depth_p80=excluded.depth_p80,
                depth_p95=excluded.depth_p95,
                vol_30s_mean=excluded.vol_30s_mean,
                vol_30s_std=excluded.vol_30s_std,
                sample_count=excluded.sample_count
            """,
            (
                row["market_ticker"],
                row["asof_ts_ms"],
                row.get("spread_p50"),
                row.get("spread_p80"),
                row.get("spread_p95"),
                row.get("depth_p20"),
                row.get("depth_p50"),
                row.get("depth_p80"),
                row.get("depth_p95"),
                row.get("vol_30s_mean"),
                row.get("vol_30s_std"),
                row.get("sample_count"),
            ),
        )
        self.conn.commit()

    def get_orderbook_metrics(
        self, market_ticker: str, start_ts_ms: int, end_ts_ms: int
    ) -> pd.DataFrame:
        """Retrieve orderbook metrics in a time range."""
        query = (
            "SELECT * FROM orderbook_metrics WHERE market_ticker = ? "
            "AND ts_ms BETWEEN ? AND ? ORDER BY ts_ms"
        )
        return pd.read_sql(query, self.conn, params=(market_ticker, start_ts_ms, end_ts_ms))

    def get_latest_baseline(self, market_ticker: str) -> Optional[Dict[str, Any]]:
        """Return the most recent baseline for a market."""
        cursor = self.conn.execute(
            """
            SELECT * FROM regime_baselines
            WHERE market_ticker = ?
            ORDER BY asof_ts_ms DESC
            LIMIT 1
            """,
            (market_ticker,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None

    def get_many_latest_baselines(self, market_tickers: List[str]) -> Dict[str, Dict[str, Any]]:
        """Return latest baselines keyed by market ticker."""
        if not market_tickers:
            return {}
        placeholders = ",".join("?" for _ in market_tickers)
        query = (
            "SELECT * FROM regime_baselines WHERE market_ticker IN ("
            + placeholders
            + ")"
        )
        df = pd.read_sql(query, self.conn, params=market_tickers)
        if df.empty:
            return {}
        df = df.sort_values(["market_ticker", "asof_ts_ms"], ascending=[True, False])
        latest = df.groupby("market_ticker").head(1)
        return {row["market_ticker"]: row.to_dict() for _, row in latest.iterrows()}

    def update_feature_cache(self, market_ticker: str, updates: Dict[str, Any]) -> None:
        """Insert or update rolling feature cache for a market."""
        existing = self.get_feature_cache(market_ticker)
        if existing is None:
            data = {
                "market_ticker": market_ticker,
                "last_ts_ms": updates.get("last_ts_ms"),
                "ewma_mid": updates.get("ewma_mid"),
                "ewma_var": updates.get("ewma_var"),
                "last_mid": updates.get("last_mid"),
                "last_spread": updates.get("last_spread"),
                "last_depth": updates.get("last_depth"),
            }
            self.conn.execute(
                """
                INSERT INTO feature_cache (
                    market_ticker, last_ts_ms, ewma_mid, ewma_var, last_mid, last_spread, last_depth
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["market_ticker"],
                    data["last_ts_ms"],
                    data["ewma_mid"],
                    data["ewma_var"],
                    data["last_mid"],
                    data["last_spread"],
                    data["last_depth"],
                ),
            )
        else:
            fields = ["last_ts_ms", "ewma_mid", "ewma_var", "last_mid", "last_spread", "last_depth"]
            values = [updates.get(field, existing.get(field)) for field in fields]
            self.conn.execute(
                """
                UPDATE feature_cache
                SET last_ts_ms = ?, ewma_mid = ?, ewma_var = ?, last_mid = ?, last_spread = ?, last_depth = ?
                WHERE market_ticker = ?
                """,
                (*values, market_ticker),
            )
        self.conn.commit()

    def get_feature_cache(self, market_ticker: str) -> Optional[Dict[str, Any]]:
        """Return feature cache row for a market."""
        cursor = self.conn.execute(
            "SELECT * FROM feature_cache WHERE market_ticker = ?", (market_ticker,)
        )
        row = cursor.fetchone()
        return dict(row) if row else None
