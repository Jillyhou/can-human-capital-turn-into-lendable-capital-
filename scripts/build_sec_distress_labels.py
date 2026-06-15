#!/usr/bin/env python3
"""Build binary company-level distress labels from 8-K text patterns."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
CACHE_8K = ROOT / 'data/raw/8k'
PANEL = ROOT / 'data/interim/pilot_panel.parquet'
OUT = ROOT / 'data/interim/distress_labels_sec.csv'

BANKRUPTCY_PATTERNS = (
    re.compile(r'item\s+1\.03', re.I),
    re.compile(r'item\s+1\.04', re.I),
    re.compile(r'bankruptcy', re.I),
    re.compile(r'insolvency', re.I),
    re.compile(r'receivership', re.I),
    re.compile(r'chapter\s+11', re.I),
    re.compile(r'chapter\s+7', re.I),
    re.compile(r'debt\s+restructuring', re.I),
    re.compile(r'foreclosure', re.I),
)


def main() -> int:
    panel = pd.read_parquet(PANEL)
    all_quarters = sorted(panel['quarter'].unique().tolist())
    universe = sorted(panel['company_id'].astype(str).unique().tolist())
    ciks = panel[['company_id', 'cik']].drop_duplicates('company_id')
    ciks = ciks[ciks['cik'].notna() & (ciks['cik'].astype(str).str.strip() != '')]
    cik_map = {str(r['company_id']): str(r['cik']).strip() for _, r in ciks.iterrows()}

    distressed_companies = set()
    for cid in universe:
        cik = cik_map.get(cid)
        if not cik:
            continue
        files = sorted(CACHE_8K.glob(f'{cik}__*.html'))
        for fp in files:
            text = fp.read_text(errors='ignore')
            if not any(p.search(text) for p in BANKRUPTCY_PATTERNS):
                continue
            distressed_companies.add(cid)
            break

    print(f'distressed companies: {len(distressed_companies)}')
    rows = []
    for cid in universe:
        label = 1 if cid in distressed_companies else 0
        for q in all_quarters:
            rows.append({
                'company_id': cid,
                'quarter': q,
                'is_distress': label,
            })

    df = pd.DataFrame(rows)
    df = df.drop_duplicates(['company_id', 'quarter'])
    df.to_csv(OUT, index=False)
    print(f'wrote {OUT} ({len(df)} rows)')
    print('positive rows', int(df['is_distress'].sum()))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
