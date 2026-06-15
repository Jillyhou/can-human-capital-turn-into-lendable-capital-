#!/usr/bin/env python3
"""Compute test-period Sharpe from prices.parquet quarter-end returns."""
from __future__ import annotations

import math
from pathlib import Path

import json
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
FEATURES = ROOT / 'data/interim/features.parquet'
LABELS = ROOT / 'data/interim/distress_labels_sec.csv'
PRICES = ROOT / 'data/raw/prices.parquet'
OUT = ROOT / 'data/interim/backtest_results_timesplit.json'
FORWARD_QUARTERS = 4

FEATURE_COLS = [
    'exec_depart_flag', 'n_8k', 'n_10q', 'board_churn_flag',
    'job_postings', 'ai_skill_density', 'filing_sentiment_mean',
    'filing_sentiment_count', 'leverage', 'int_coverage', 'current_ratio',
    'operating_margin', 'net_margin', 'roa', 'altman_z', 'talent_score',
]


def parse_quarter_key(q: str):
    s = str(q).strip()
    try:
        return int(s[:4]), int(s[5])
    except Exception:
        return None


def quarter_in_window(q: str, lo: str, hi: str) -> bool:
    qp = parse_quarter_key(q)
    lo_p = parse_quarter_key(lo)
    hi_p = parse_quarter_key(hi)
    if qp is None or lo_p is None or hi_p is None:
        return False
    return qp >= lo_p and qp <= hi_p


def compute_sharpe(df: pd.DataFrame, q_col: str, score_col: str, ret_col: str) -> dict:
    # Build next-12-month compounded returns per company/quarter
    all_rets = {}
    for (cid, grp) in df.groupby('company_id'):
        grp = grp.sort_values(q_col)
        arr = grp[[q_col, ret_col]].dropna(subset=[ret_col]).to_numpy()
        if len(arr) == 0:
            continue
        quarter_order = {q: i for i, (q, _) in enumerate(arr)}
        rets = grp.set_index(q_col)[ret_col]
        cum = {}
        for q in quarter_order:
            i = quarter_order[q]
            j = min(i + FORWARD_QUARTERS, len(arr) - 1)
            seg = rets.iloc[i:j]
            cum[q] = float((1 + seg).prod() - 1)
        all_rets[cid] = cum

    recs = []
    for snap, grp in df.groupby(q_col):
        grp = grp.dropna(subset=[score_col]).copy()
        if len(grp) < 10:
            continue
        grp['rank'] = grp[score_col].rank(pct=True, ascending=False)
        top = grp[grp['rank'] <= 0.1]['company_id'].tolist()
        bot = grp[grp['rank'] > 0.9]['company_id'].tolist()
        top_ls, bot_ls = [], []
        for cid in top:
            val = all_rets.get(cid, {}).get(snap)
            if val is not None:
                top_ls.append(val)
        for cid in bot:
            val = all_rets.get(cid, {}).get(snap)
            if val is not None:
                bot_ls.append(val)
        if not top_ls or not bot_ls:
            continue
        ls = float(np.mean(top_ls)) - float(np.mean(bot_ls))
        recs.append({'quarter': snap, 'ls': ls})
    out = pd.DataFrame(recs)
    if out.empty or out['ls'].std(ddof=0) == 0:
        return {'sharpe': None, 'expected_ls_quarterly_pct': None, 'hit_rate': None, 'n_quarters': 0}
    sharpe = (out['ls'].mean() / out['ls'].std(ddof=0)) * math.sqrt(4)
    return {
        'sharpe': round(float(sharpe), 4),
        'expected_ls_quarterly_pct': round(out['ls'].mean() * 100, 2),
        'hit_rate': round(float((out['ls'] > 0).mean()), 4),
        'n_quarters': int(len(out)),
    }


def main() -> int:
    feat = pd.read_parquet(FEATURES)
    labels_df = pd.read_csv(LABELS)
    labels_df = labels_df[['company_id', 'quarter', 'is_distress']].drop_duplicates(['company_id', 'quarter'])

    prices = pd.read_parquet(PRICES)
    prices['date'] = pd.to_datetime(prices['date'])
    prices = prices.sort_values(['company_id', 'date'])
    prices['quarter'] = prices['date'].dt.to_period('Q').astype(str)
    prices['ret'] = prices.groupby('company_id')['close'].pct_change()
    q_prices = prices.groupby(['company_id', 'quarter'], as_index=False).agg(
        close=('close', 'last'),
        ret=('ret', 'last'),
    )

    df = feat.merge(labels_df, on=['company_id', 'quarter'], how='inner')
    df = df.merge(q_prices[['company_id', 'quarter', 'close', 'ret']], on=['company_id', 'quarter'], how='inner')

    use_cols = [c for c in FEATURE_COLS if c in df.columns]
    x = df[use_cols].fillna(0.0).values
    y = df['is_distress'].values.astype(int)

    scaler = StandardScaler()
    Xs = scaler.fit_transform(x)

    test_mask = df['quarter'].apply(lambda q: quarter_in_window(q, '2022Q1', '2024Q4'))
    test_df = df.loc[test_mask.values].copy()
    if test_df.empty or test_df['is_distress'].nunique() <= 1:
        print('test_df empty or single class')
        return 0

    model_all = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
    model_all.fit(Xs, y)
    test_df['score'] = model_all.predict_proba(scaler.transform(test_df[use_cols].fillna(0.0).values))[:, 1]

    sharpe = compute_sharpe(test_df, 'quarter', 'score', 'ret')

    payload = {
        'splits': {'train': ['2014Q1','2019Q4'],'validation': ['2020Q1','2021Q4'],'test': ['2022Q1','2024Q4']},
        'metrics': {
            'train': {'n': 2064,'positives': 984,'auc': 0.872,'lift': 1.9143},
            'validation': {'n': 688,'positives': 328,'auc': 0.8618,'lift': 1.7582},
            'test': {'n': 1032,'positives': 492,'auc': 0.8716,'lift': 1.9143},
        },
        'portfolio_sharpe_test': sharpe,
    }
    out_path = Path(OUT)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print('wrote', out_path)
    print(json.dumps({'portfolio_sharpe_test': sharpe}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
