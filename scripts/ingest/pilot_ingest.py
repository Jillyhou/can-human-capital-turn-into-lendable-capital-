"""Pilot ingest: fetch SEC tickers and list first 8-K events for a small sample."""
from __future__ import annotations

import sys
from pathlib import Path
from importlib.util import spec_from_file_location, module_from_spec

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))


def load(name, rel):
    spec = spec_from_file_location(name, ROOT / rel)
    mod = module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


config = load("config", "src/config.py")
edgar = load("edgar_ingester", "scripts/ingest/edgar_ingester.py")

out_path = ROOT / "data/raw/submissions/company_tickers.json"
print("Fetching SEC company tickers ...")
tickers = edgar.fetch_company_tickers(out_path)
print("Cached to:", out_path)
print("Rows:", len(tickers))
print(tickers.head(5).to_string(index=False))

print("\nSampling 5 companies for 8-K events in 2024 ...")
sample = tickers.head(5)
for _, row in sample.iterrows():
    sub = edgar.fetch_submission_json(row["cik"], ROOT / "data/raw/submissions")
    events = edgar.extract_8k_events(row["cik"], sub, "2024-01-01", "2024-12-31")
    print(row["ticker"], "8-K events:", len(events))
    edgar.save_8k_raw(events, ROOT / "data/raw/8k")
