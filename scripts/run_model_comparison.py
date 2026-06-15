#!/usr/bin/env python3
"""Direct logistic vs TabPFN comparison on the same time-split."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler
from tabpfn import TabPFNClassifier

ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
FEATURES = ROOT / 'data/interim/features.parquet'
LABELS = ROOT / 'data/interim/distress_labels_sec.csv'
PRICES = ROOT / 'data/raw/prices.parquet'
OUT = ROOT / 'data/interim/model_comparison.json'

FEATURE_COLS = [
    'n_8k', 'n_10q', 'board_churn_flag',
    'job_postings', 'ai_skill_density', 'filing_sentiment_mean',
    'filing_sentiment_count', 'leverage', 'int_coverage', 'current_ratio',
    'operating_margin', 'net_margin', 'roa', 'altman_z', 'talent_score',
]

SPLITS = {
    'train': ('2014Q1', '2019Q4'),
    'validation': ('2020Q1', '2021Q4'),
    'test': ('2022Q1', '2024Q4'),
}


def quarter_range(df, start, end):
    m = (df['_q'] >= start) & (df['_q'] <= end)
    sub = df.loc[m, FEATURE_COLS + ['is_distress']].copy()
    return sub[FEATURE_COLS].values, sub['is_distress'].values.astype(int), sub.index


def make_frames():
    df = pd.read_parquet(FEATURES)
    labels = pd.read_csv(LABELS)[['company_id', 'quarter', 'is_distress']].drop_duplicates(['company_id', 'quarter'])
    df = df.merge(labels, on=['company_id', 'quarter'], how='inner')
    df['_q'] = df['quarter'].astype(str).str.strip()
    for c in FEATURE_COLS:
        if c not in df.columns:
            df[c] = 0.0
    df[FEATURE_COLS] = df[FEATURE_COLS].fillna(0.0)
    return df


def compute_price_map(prices):
    if {'close', 'company_id', 'date'}.issubset(prices.columns):
        prices = prices[['company_id', 'date', 'close']].dropna().sort_values(['company_id', 'date']).copy()
        prices['quarter'] = prices['date'].dt.to_period('Q').astype(str)
        prices['q_ret'] = prices.groupby('company_id')['close'].pct_change()
        qr = prices.groupby(['company_id', 'quarter'])['q_ret'].sum(min_count=1)
        h12 = {}
        for (cid, q), v in qr.items():
            q = str(q)
            h12[(str(cid), q)] = float(v)
        return h12
    return {}


def long_short_sharpe(df_idx, scores, prices_map):
    rows = []
    for i in range(len(scores)):
        cid = str(df_idx['company_id'].iat[i])
        q = str(df_idx['quarter'].iat[i])
        r = prices_map.get((cid, q))
        if r is None or not np.isfinite(r):
            continue
        rows.append((scores[i], r))
    if not rows:
        return {'sharpe': None, 'expected_ls_quarterly_pct': None, 'hit_rate': None, 'n_quarters': 0}
    s = np.array([r[0] for r in rows])
    r = np.array([r[1] for r in rows])
    top_mask = s >= np.percentile(s, 90)
    bot_mask = s <= np.percentile(s, 10)
    ls = []
    for i in range(len(s)):
        if top_mask[i]:
            ls.append(r[bot_mask].mean() - r[top_mask].mean())
    if not ls:
        return {'sharpe': None, 'expected_ls_quarterly_pct': None, 'hit_rate': None, 'n_quarters': 0}
    ls = np.array(ls)
    mu = float(np.mean(ls))
    sd = float(np.std(ls, ddof=1))
    sharpe = float(mu / sd * math.sqrt(4)) if sd > 1e-12 else None
    return {
        'sharpe': round(sharpe, 4) if sharpe is not None else None,
        'expected_ls_quarterly_pct': round(mu, 4) if np.isfinite(mu) else None,
        'hit_rate': round(float(np.mean(ls > 0)), 4) if len(ls) else None,
        'n_quarters': int(len(ls)),
    }


def main() -> int:
    df = make_frames()
    prices = pd.read_parquet(PRICES)
    prices_map = compute_price_map(prices)
    splits = {k: quarter_range(df, s, e) for k, (s, e) in SPLITS.items()}

    X_tr, y_tr, _ = splits['train']
    scaler = StandardScaler()
    scaler.fit(X_tr)

    models = {
        'logistic': LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000),
        'tabpfn': TabPFNClassifier(ignore_pretraining_limits=False),
    }
    out = {}
    for name, model in models.items():
        if name == 'logistic':
            model.fit(scaler.transform(X_tr), y_tr)
        else:
            model.fit(scaler.transform(X_tr), y_tr)
        res = {}
        for split_name, (X, y, idx) in splits.items():
            if X.shape[0] == 0:
                res[split_name] = {'n': 0, 'positives': 0, 'auc': None, 'lift': None, 'portfolio_sharpe_test': None}
                continue
            Xs = scaler.transform(X)
            if name == 'logistic':
                prob = model.predict_proba(Xs)[:, 1]
            else:
                prob = model.predict_proba(Xs)[:, 1]
            auc = roc_auc_score(y, prob)
            rate = float(y.mean())
            top_decile = float(np.percentile(prob, 90))
            top_mask = prob >= top_decile
            top_rate = float(y[top_mask].mean()) if top_mask.sum() > 0 else 0.0
            lift = float(top_rate / rate) if rate > 1e-12 else None
            sharpe = long_short_sharpe(df.loc[idx, ['company_id', 'quarter']], prob, prices_map) if split_name == 'test' else None
            res[split_name] = {
                'n': int(X.shape[0]),
                'positives': int(y.sum()),
                'auc': round(auc, 4),
                'lift': round(lift, 4) if lift is not None else None,
                'portfolio_sharpe_test': sharpe,
            }
        out[name] = res

    OUT.write_text(json.dumps(out, indent=2), encoding='utf-8')
    print(json.dumps(out, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
