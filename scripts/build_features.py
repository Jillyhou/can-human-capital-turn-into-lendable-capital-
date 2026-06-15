#!/usr/bin/env python3
"Build full feature matrix for pilot panel: all signal categories."
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
sys.path.insert(0, str(ROOT / 'src'))


def sanitize_quarter(q):
    if q is None:
        return None
    s = str(q).strip()
    if not s or s == '0' or s == '0.0' or s == 'nan':
        return None
    m = re.search(r'(\d{4})Q([1-4])', s)
    if not m:
        return None
    return f"{int(m.group(1))}Q{int(m.group(2))}"

from features.filing_volume import filing_volume
from features.board_churn import board_churn
from features.glassdoor_sentiment import glassdoor_sentiment
from features.job_postings import job_postings
from features.financial_ratios import financial_ratios
from features.filing_sentiment import filing_sentiment
from model.talent_score import score_panel

panel = pd.read_parquet(ROOT / 'data/interim/pilot_panel.parquet')
print('panel shape', panel.shape)

from features.items_parser import depart_flag_for_cik

ciks = panel[['company_id', 'cik']].drop_duplicates() if 'cik' in panel.columns else panel[['company_id', 'cik']].drop_duplicates()
print('cik map', ciks.to_dict(orient='records'))
flags = []
for _, row in panel.iterrows():
    cik = str(row.get('cik') or '') if isinstance(row, dict) else str(row.get('cik') or '')
    if not cik:
        flags.append(0)
        continue
    flags.append(depart_flag_for_cik(cik, ROOT))
panel = panel.copy()
panel['exec_depart_flag'] = flags
print('exec_depart_flag nonzero count', int(pd.Series(flags).gt(0).sum()))

fv = filing_volume(panel, ROOT)
print('filing_volume cols', fv.columns.tolist())

bc = board_churn(panel, ROOT)
print('board_churn shape', bc.shape)

gd = glassdoor_sentiment(panel, ROOT)
print('glassdoor shape', gd.shape)

jp = job_postings(panel, ROOT)
print('job_postings shape', jp.shape)
# Option C: convert to coverage flag; keep explicit missingness for transparency
jp['job_postings'] = jp['job_postings'].fillna(0.0).gt(0).astype(float)

fr = financial_ratios(panel, ROOT)
print('financial_ratios shape', fr.shape)

fs = filing_sentiment(panel, ROOT)
print('filing_sentiment shape', fs.shape)
print('filing_sentiment nonzero count', int(fs['filing_sentiment_count'].gt(0).sum()))

merge_keys = ['company_id', 'quarter']
panel = panel.loc[panel[merge_keys[1]].apply(sanitize_quarter).notna()].copy()
for frame in (fv, bc, gd, jp, fs, fr):
    if merge_keys[1] in frame.columns:
        frame = frame.loc[frame[merge_keys[1]].apply(sanitize_quarter).notna()].copy()
feat = (
    panel[merge_keys + ['exec_depart_flag']]
    .merge(fv, on=merge_keys, how='left')
    .merge(bc, on=merge_keys, how='left')
    .merge(gd, on=merge_keys, how='left')
    .merge(jp, on=merge_keys, how='left')
    .merge(fs, on=merge_keys, how='left')
    .merge(fr, on=merge_keys, how='left')
)

feat.to_parquet(ROOT / 'data/interim/features.parquet', index=False)
print('feature matrix saved', feat.shape)

# Canonical feature set used by backtest / talent score; fill any missing columns with NaN
canonical = [
    'exec_depart_flag', 'n_8k', 'n_10q', 'board_churn_flag',
    'gd_rating', 'gd_ceo_approval', 'gd_recommend', 'gd_volume', 'gd_missing',
    'job_postings', 'ai_skill_density', 'job_postings_missing', 'source',
    'filing_sentiment_mean', 'filing_sentiment_min', 'filing_sentiment_max',
    'filing_sentiment_std', 'filing_sentiment_count',
    'leverage', 'int_coverage', 'current_ratio', 'operating_margin', 'net_margin', 'roa', 'altman_z',
    'talent_score',
]
missing = [c for c in canonical if c not in feat.columns]
if missing:
    print('adding missing columns:', missing)
    for c in missing:
        feat[c] = float('nan')
feat = feat[['company_id', 'quarter'] + [c for c in canonical if c in feat.columns]]
feat = score_panel(feat)
feat.to_parquet(ROOT / 'data/interim/features.parquet', index=False)
print('feature matrix saved (final)', feat.shape)

print('nonzero counts:')
for col in ['exec_depart_flag', 'n_8k', 'n_10q', 'board_churn_flag', 'gd_rating', 'job_postings', 'leverage', 'filing_sentiment_count']:
    if col in feat.columns:
        print(' ', col, ':', int(feat[col].fillna(0).gt(0).sum()))
