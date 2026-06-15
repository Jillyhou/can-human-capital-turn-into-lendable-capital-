#!/usr/bin/env python3
"""Rebuild prices.parquet for the current 86-company panel."""
from __future__ import annotations

import json, time
from pathlib import Path

import pandas as pd

ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
PANEL = ROOT / 'data/interim/pilot_panel.parquet'
PRICES = ROOT / 'data/raw/prices.parquet'


def main() -> int:
    if not PANEL.exists():
        raise FileNotFoundError(PANEL)
    panel = pd.read_parquet(PANEL)
    tickers = sorted(panel['ticker'].dropna().astype(str).unique().tolist())
    print(f'rebuilding prices for {len(tickers)} tickers')

    rows = []
    for tk in tickers:
        try:
            frame = pd.read_parquet(PRICES) if PRICES.exists() else pd.DataFrame(columns=['company_id', 'date', 'close'])
            if tk in set(frame['company_id'].astype(str).tolist() if not frame.empty else []):
                continue
        except Exception:
            frame = pd.DataFrame(columns=['company_id', 'date', 'close'])
        try:
            import yfinance as yf
            hist = yf.Ticker(tk).history(start='2014-01-01', end='2025-01-01', interval='1d', auto_adjust=True, actions=False)
        except Exception as exc:
            print('skip', tk, 'fetch failed:', exc)
            continue
        if hist is None or hist.empty:
            print('skip', tk, 'empty history')
            continue
        hist = hist.reset_index()
        hist['company_id'] = tk
        hist = hist.rename(columns={'Date': 'date', 'Close': 'close'})
        hist['date'] = pd.to_datetime(hist['date']).dt.tz_localize(None)
        rows.append(hist[['company_id', 'date', 'close']])
        time.sleep(0.05)

    if not rows:
        print('no new price rows')
        return 0
    new = pd.concat(rows, ignore_index=True)
    if PRICES.exists():
        old = pd.read_parquet(PRICES)
        new = pd.concat([old, new], ignore_index=True).drop_duplicates(['company_id', 'date'])
    new.to_parquet(PRICES, index=False)
    print('saved prices.parquet:', new.shape[0], 'rows', new['company_id'].nunique(), 'companies')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
