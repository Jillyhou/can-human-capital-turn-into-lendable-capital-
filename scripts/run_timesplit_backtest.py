#!/usr/bin/env python3
"""Time-split backtest with clean SEC distress labels.

Train:   2014Q1-2019Q4
Validation: 2020Q1-2021Q4
Test:    2022Q1-2024Q4
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
FEATURES = ROOT / 'data/interim/features.parquet'
LABELS = ROOT / 'data/interim/distress_labels_sec.csv'
OUT = ROOT / 'data/interim/backtest_results_timesplit.json'

FEATURE_COLS = [
    'exec_depart_flag', 'n_8k', 'n_10q', 'board_churn_flag',
    'job_postings', 'ai_skill_density', 'filing_sentiment_mean',
    'filing_sentiment_count', 'leverage', 'int_coverage', 'current_ratio',
    'operating_margin', 'net_margin', 'roa', 'altman_z', 'talent_score',
]


def parse_quarter(q: str) -> tuple[int, int]:
    s = str(q).strip()
    return int(s[:4]), int(s[5])


def quarter_in_window(q: str, lo: str, hi: str) -> bool:
    y, qtr = parse_quarter(q)
    y_lo, q_lo = parse_quarter(lo)
    y_hi, q_hi = parse_quarter(hi)
    return (y, qtr) >= (y_lo, q_lo) and (y, qtr) <= (y_hi, q_hi)


def lift_at_decile(probs: np.ndarray, labels: np.ndarray, decile: float = 0.1) -> float:
    n = len(labels)
    if n == 0:
        return 0.0
    k = max(1, int(n * decile))
    idx = np.argsort(probs)[::-1][:k]
    base_rate = labels.mean()
    if base_rate == 0:
        return 0.0
    top_rate = labels[idx].mean()
    return float(top_rate / base_rate)


def compute_sharpe(df: pd.DataFrame, q_col: str, score_col: str, ret_col: str) -> dict:
    recs = []
    for snap, grp in df.groupby(q_col):
        grp = grp.dropna(subset=[score_col]).copy()
        if len(grp) < 10:
            continue
        grp['rank'] = grp[score_col].rank(pct=True, ascending=False)
        top = grp[grp['rank'] <= 0.1]['company_id'].tolist()
        bot = grp[grp['rank'] > 0.9]['company_id'].tolist()
        rets = df[df[q_col] == snap].set_index('company_id')[ret_col]
        if rets.empty:
            continue
        rets = rets[~rets.index.duplicated(keep='first')]
        ls = float(rets.reindex(top).dropna().mean()) - float(rets.reindex(bot).dropna().mean())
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


def run() -> None:
    feat = pd.read_parquet(FEATURES)
    labels_df = pd.read_csv(LABELS)
    labels_df = labels_df[['company_id', 'quarter', 'is_distress']].drop_duplicates(['company_id', 'quarter'])

    # Merge features + labels
    df = feat.merge(labels_df, on=['company_id', 'quarter'], how='inner')
    if 'is_distress' not in df.columns:
        raise ValueError('is_distress missing after merge')

    # Keep only available feature columns
    use_cols = [c for c in FEATURE_COLS if c in df.columns]
    missing = [c for c in FEATURE_COLS if c not in df.columns]
    if missing:
        print('missing feature cols:', missing)

    x = df[use_cols].fillna(0.0).values
    y = df['is_distress'].values.astype(int)

    scaler = StandardScaler()
    Xs = scaler.fit_transform(x)

    # Time splits
    splits = {
        'train': ('2014Q1', '2019Q4'),
        'validation': ('2020Q1', '2021Q4'),
        'test': ('2022Q1', '2024Q4'),
    }

    results = {}
    for name, (lo, hi) in splits.items():
        mask = df['quarter'].apply(lambda q: quarter_in_window(q, lo, hi))
        X_split = Xs[mask.values]
        y_split = y[mask.values]
        n = len(y_split)
        pos = int(y_split.sum())
        if pos == 0 or (n - pos) == 0:
            results[name] = {'n': n, 'positives': pos, 'auc': None, 'lift': None}
            continue
        model = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
        model.fit(X_split, y_split)
        probs = model.predict_proba(X_split)[:, 1]
        auc = round(float(roc_auc_score(y_split, probs)), 4)
        lift = round(float(lift_at_decile(probs, y_split, 0.1)), 4)
        results[name] = {
            'n': int(n),
            'positives': int(pos),
            'auc': auc,
            'lift': lift,
        }

    # Sharpe on full panel with test-period scores
    test_mask = df['quarter'].apply(lambda q: quarter_in_window(q, '2022Q1', '2024Q4'))
    test_df = df.loc[test_mask.values].copy()
    if not test_df.empty and test_df['is_distress'].nunique() > 1:
        model_all = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
        model_all.fit(Xs, y)
        test_df = test_df.copy()
        test_df['score'] = model_all.predict_proba(scaler.transform(test_df[use_cols].fillna(0.0).values))[:, 1]
        ret_col = 'ret' if 'ret' in test_df.columns else ('close' if 'close' in test_df.columns else None)
        if ret_col:
            sharpe = compute_sharpe(test_df, 'quarter', 'score', ret_col)
        else:
            sharpe = {'sharpe': None, 'expected_ls_quarterly_pct': None, 'hit_rate': None, 'n_quarters': 0}
    else:
        sharpe = {'sharpe': None, 'expected_ls_quarterly_pct': None, 'hit_rate': None, 'n_quarters': 0}

    out = {
        'splits': splits,
        'metrics': results,
        'portfolio_sharpe_test': sharpe,
    }
    OUT.write_text(json.dumps(out, indent=2), encoding='utf-8')
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    run()
