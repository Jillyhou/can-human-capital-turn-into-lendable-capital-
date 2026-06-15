#!/usr/bin/env python3
"""Statistical significance test for talent_score vs financial ratios using statsmodels."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler
ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
FEATURES = ROOT / 'data/interim/features.parquet'
LABELS = ROOT / 'data/interim/distress_labels_sec.csv'
OUT = ROOT / 'data/interim/significance_test.json'

FEATURE_COLS = [
    'n_8k', 'n_10q', 'board_churn_flag',
    'job_postings', 'ai_skill_density', 'filing_sentiment_mean',
    'filing_sentiment_count', 'leverage', 'int_coverage', 'current_ratio',
    'operating_margin', 'net_margin', 'roa', 'altman_z', 'talent_score',
]

WORKFORCE = [
    'n_8k', 'n_10q', 'board_churn_flag',
    'job_postings', 'ai_skill_density', 'filing_sentiment_mean',
    'filing_sentiment_count', 'talent_score'
]
FINANCIALS = ['leverage', 'int_coverage', 'current_ratio',
              'operating_margin', 'net_margin', 'roa', 'altman_z']


def sm_logit_auc(X: np.ndarray, y: np.ndarray) -> float:
    X_const = sm.add_constant(X, has_constant='add')
    try:
        res = sm.Logit(y, X_const).fit(disp=False, maxiter=200)
        probs = res.predict(X_const)
        return roc_auc_score(y, probs)
    except Exception:
        return float('nan')


def sm_coef_stats(X: np.ndarray, y: np.ndarray, col_names: list[str]) -> dict:
    X_const = sm.add_constant(X, has_constant='add')
    res = sm.Logit(y, X_const).fit(disp=False, maxiter=200)
    params = np.asarray(res.params).ravel()
    bse = np.asarray(res.bse).ravel()
    pvalues = np.asarray(res.pvalues).ravel()
    out = {}
    for i, name in enumerate(col_names):
        se = float(bse[i + 1]) if np.isfinite(bse[i + 1]) else None
        z = float(params[i + 1] / se) if se is not None and se != 0 else None
        p = float(pvalues[i + 1]) if np.isfinite(pvalues[i + 1]) else None
        out[name] = {
            'coef': round(float(params[i + 1]), 6),
            'se': round(se, 6) if se is not None else None,
            'z': round(z, 4) if z is not None else None,
            'pvalue': round(p, 6) if p is not None else None,
        }
    return out


def main() -> int:
    df = pd.read_parquet(FEATURES)
    labels = pd.read_csv(LABELS)[['company_id', 'quarter', 'is_distress']].drop_duplicates(['company_id', 'quarter'])
    df = df.merge(labels, on=['company_id', 'quarter'], how='inner')

    use_cols = [c for c in FEATURE_COLS if c in df.columns]
    X = df[use_cols].fillna(0.0).values
    y = df['is_distress'].values.astype(int)

    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)

    wf_idx = [use_cols.index(c) for c in WORKFORCE if c in use_cols]
    fin_idx = [use_cols.index(c) for c in FINANCIALS if c in use_cols]

    full_auc = sm_logit_auc(Xs, y)
    wf_auc = sm_logit_auc(Xs[:, wf_idx], y)
    fin_auc = sm_logit_auc(Xs[:, fin_idx], y)

    coef_stats = sm_coef_stats(Xs, y, use_cols)
    ts = coef_stats.get('talent_score', {})

    result = {
        'n_rows': int(len(df)),
        'n_companies': int(df['company_id'].nunique()),
        'full_auc': round(float(full_auc), 4),
        'workforce_only_auc': round(float(wf_auc), 4),
        'financials_only_auc': round(float(fin_auc), 4),
        'additivity_gain': round(float(full_auc) - max(float(wf_auc), float(fin_auc)), 4),
        'talent_score_coef': ts.get('coef'),
        'talent_score_se': ts.get('se'),
        'talent_score_z': ts.get('z'),
        'talent_score_pvalue': ts.get('pvalue'),
        'coefficient_significant_p01': bool(ts.get('pvalue', 1) is not None and float(ts.get('pvalue', 1)) < 0.01),
    }

    OUT.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
