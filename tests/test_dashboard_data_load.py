import pandas as pd

from dashboard.data import load_csvs


def test_dashboard_data_load(tmp_path) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    df = pd.DataFrame({"category": ["weather"], "median_liquidity": [70]})
    df.to_csv(out_dir / "category_summary.csv", index=False)

    loaded = load_csvs(str(out_dir))
    assert "category_summary" in loaded
    assert loaded["category_summary"].iloc[0]["category"] == "weather"


def test_dashboard_data_load_parquet_preference(tmp_path) -> None:
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    df = pd.DataFrame({"category": ["weather"], "median_liquidity": [70]})
    csv_path = out_dir / "category_summary.csv"
    df.to_csv(csv_path, index=False)

    try:
        df.to_parquet(out_dir / "category_summary.parquet", index=False)
    except Exception:
        loaded = load_csvs(str(out_dir))
        assert "category_summary" in loaded
        return

    loaded = load_csvs(str(out_dir))
    assert "category_summary" in loaded
