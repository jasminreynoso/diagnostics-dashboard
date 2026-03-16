# Diagnostics Dashboard

## Run locally

```bash
pip install -r requirements.txt
streamlit run dashboard/app.py -- --out_dir ./out --shadow ./shadow.jsonl
```

Environment variables:
- `DASH_OUT_DIR`
- `DASH_SHADOW_LOG`
- `DASH_PREV_OUT_DIR`
- `KALSHI_API_KEY`
- `KALSHI_PRIVATE_KEY_PATH` (chmod 600 recommended)

## Sample data

```bash
python -m diagnostics.sample_logs generate --out ./sample_shadow.jsonl --n_markets 20 --minutes 60 --seed 1337
python -m diagnostics.cli run_once --shadow_log ./sample_shadow.jsonl --out_dir ./out
```

Then run the dashboard with the outputs in `./out`.
