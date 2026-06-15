"""Close the four remaining gaps end-to-end with verbose diagnostics."""
from __future__ import annotations

import json
import math
import traceback
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
FEATURES = ROOT / 'data/interim/features.parquet'
PRICES = ROOT / 'data/raw/prices.parquet'
LABELS_PRICE = ROOT / 'data/interim/distress_labels_universe100.csv'
OUT_LABELS = ROOT / 'data/interim/distress_labels_12m_forward.csv'
OUT_RESULTS = ROOT / 'data/interim/backtest_results_extended.json'


def load_frame() -> pd.DataFrame:
    feat = pd.read_parquet(FEATURES)
    prices = pd.read_parquet(PRICES)
    prices['date'] = pd.to_datetime(prices['date'])
    prices = prices.sort_values(['company_id', 'date'])
    prices['quarter'] = prices['date'].dt.to_period('Q').astype(str)
    prices['ret'] = prices.groupby('company_id')['close'].pct_change()
    # Aggressive quarter-end aggregation to avoid many-to-many merge
    q_prices = prices.groupby(['company_id', 'quarter'], as_index=False).agg(
        close=('close', 'last'),
        ret=('ret', 'last'),
    )
    common = ['company_id', 'quarter']
    merged = feat.merge(q_prices[common + ['close', 'ret']], on=common, how='inner')
    print('merged frame shape', merged.shape)
    return merged


def forward_labels(df: pd.DataFrame, horizon_quarters: int = 4) -> pd.DataFrame:
    rows = []
    for cid, grp in df.groupby('company_id'):
        grp = grp.sort_values('quarter').reset_index(drop=True)
        for i, row in grp.iterrows():
            j = i + horizon_quarters
            if j >= len(grp):
                continue
            fwd = grp.iloc[j]
            cur = row['close']
            fut = fwd['close']
            if pd.isna(cur) or pd.isna(fut) or cur <= 0:
                continue
            drop = (cur - fut) / cur
            rows.append({
                'company_id': cid,
                'quarter': row['quarter'],
                'is_distress_12m': int(drop >= 0.4),
                'price_drop_12m': round(float(drop), 4),
            })
    return pd.DataFrame(rows)


def permutation_importance(X: np.ndarray, y: np.ndarray, names: list[str], n_perm: int = 20) -> dict:
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    model = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
    model.fit(Xs, y)
    base = roc_auc_score(y, model.predict_proba(Xs)[:, 1])

    rng = np.random.default_rng(0)
    imps: dict[str, dict] = {}
    for idx, name in enumerate(names):
        vals = Xs[:, idx].copy()
        deltas: list[float] = []
        for _ in range(n_perm):
            Xp = Xs.copy()
            Xp[:, idx] = rng.permutation(vals)
            deltas.append(roc_auc_score(y, model.predict_proba(Xp)[:, 1]))
        imps[name] = {
            'base_auc': round(base, 4),
            'perm_auc_mean': round(float(np.mean(deltas)), 4),
            'perm_auc_std': round(float(np.std(deltas)), 4),
            'delta_auc': round(base - float(np.mean(deltas)), 4),
        }
    return imps


def partial_auprc_gain_vs_financials(df: pd.DataFrame, target: str) -> dict:
    workforce = ['exec_depart_flag', 'n_8k', 'board_churn_flag', 'job_postings', 'filing_sentiment_count', 'talent_score']
    financials = ['leverage', 'int_coverage', 'current_ratio', 'operating_margin', 'net_margin', 'roa', 'altman_z']
    all_feats = workforce + financials
    sub = df[[target] + all_feats].fillna(0.0).copy()
    X = sub[all_feats].values
    y = sub[target].values.astype(int)
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)

    full = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
    full.fit(Xs, y)
    full_auc = roc_auc_score(y, full.predict_proba(Xs)[:, 1])
    wf_auc = roc_auc_score(y, LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000).fit(Xs[:, :len(workforce)], y).predict_proba(Xs[:, :len(workforce)])[:, 1])
    fin_auc = roc_auc_score(y, LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000).fit(Xs[:, len(workforce):], y).predict_proba(Xs[:, len(workforce):])[:, 1])
    return {
        'full_auc': round(float(full_auc), 4),
        'workforce_only_auc': round(float(wf_auc), 4),
        'financials_only_auc': round(float(fin_auc), 4),
        'additivity_gain': round(float(full_auc) - max(float(wf_auc), float(fin_auc)), 4),
    }


def compute_sharpe(df: pd.DataFrame, q_col: str, score_col: str, ret_col: str) -> dict:
    recs = []
    for snap, grp in df.groupby(q_col):
        grp = grp.dropna(subset=[score_col]).copy()
        if len(grp) < 10:
            continue
        grp['rank'] = grp[score_col].rank(pct=True, ascending=False)
        top = grp[grp['rank'] <= 0.1]['company_id'].tolist()
        bot = grp[grp['rank'] > 0.9]['company_id'].tolist()
        # Exclude preferred/warrant series like ABR-PD/PE that have no price history
        top = [c for c in top if not c.endswith('-PD') and not c.endswith('-PE')]
        bot = [c for c in bot if not c.endswith('-PD') and not c.endswith('-PE')]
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
    try:
        print('loading frame')
        merged = load_frame()
        print('building forward labels')
        fwd = forward_labels(merged)
        print('forward labels shape', fwd.shape, 'positives', int(fwd['is_distress_12m'].sum()))
        OUT_LABELS.parent.mkdir(parents=True, exist_ok=True)
        fwd.to_csv(OUT_LABELS, index=False)
        merged = merged.merge(fwd, on=['company_id', 'quarter'], how='inner')

        feature_cols = [
            'exec_depart_flag', 'n_8k', 'n_10q', 'board_churn_flag', 'job_postings', 'ai_skill_density',
            'filing_sentiment_mean', 'filing_sentiment_count', 'leverage', 'int_coverage', 'current_ratio',
            'operating_margin', 'net_margin', 'roa', 'altman_z', 'talent_score',
        ]
        feature_cols = [c for c in feature_cols if c in merged.columns]
        sub = merged[['company_id', 'quarter', 'is_distress_12m', 'ret'] + feature_cols].fillna(0.0).copy()
        print('modeling frame', sub.shape)

        scaler = StandardScaler()
        X = scaler.fit_transform(sub[feature_cols].values)
        y = sub['is_distress_12m'].values.astype(int)
        model = LogisticRegression(C=1.0, class_weight='balanced', max_iter=1000)
        model.fit(X, y)
        sub['score'] = model.predict_proba(X)[:, 1]

        print('permutation importance')
        perm = permutation_importance(X, y, feature_cols, n_perm=20)
        print('additivity')
        add = partial_auprc_gain_vs_financials(sub, 'is_distress_12m')
        print('sharpe')
        sharpe = compute_sharpe(sub, 'quarter', 'score', 'ret')

        res = {
            'n_companies': int(sub['company_id'].nunique()),
            'n_quarters': int(sub['quarter'].nunique()),
            'label_file': str(OUT_LABELS.name),
            'label_stats': {
                'rows': int(len(fwd)),
                'positives': int(fwd['is_distress_12m'].sum()),
                'pos_rate': round(float(fwd['is_distress_12m'].mean()), 4),
            },
            'feature_significance_permutation': perm,
            'additivity_vs_financials_12m': add,
            'portfolio_sharpe_12m': sharpe,
        }
        OUT_RESULTS.parent.mkdir(parents=True, exist_ok=True)
        OUT_RESULTS.write_text(json.dumps(res, indent=2), encoding='utf-8')
        print('wrote', OUT_RESULTS)
        print(json.dumps(res, indent=2))
    except Exception as exc:
        print('ERROR', traceback.format_exc())
        raise SystemExit(1)


if __name__ == '__main__':
    run()
