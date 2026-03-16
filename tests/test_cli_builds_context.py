import json
import os

from diagnostics import cli


def test_cli_builds_context(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "diag.db"
    log_path = tmp_path / "shadow.jsonl"
    out_dir = tmp_path / "out"

    entry = {
        "market_ticker": "TEST",
        "category": "weather",
        "ts_ms": 1_700_000_000_000,
        "orderbook_yes_bids": [{"price_cents": 45, "qty": 10}],
        "orderbook_no_bids": [{"price_cents": 40, "qty": 10}],
        "orderbook_ts_ms": 1_700_000_000_000,
    }
    with open(log_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")

    cli.main(["run_once", "--shadow_log", str(log_path), "--db", str(db_path), "--out_dir", str(out_dir)])

    assert (out_dir / "category_summary.csv").exists()
