"""Logistic regression talent score model."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger(__name__)


def cross_sectional_percentile_rank(panel: pd.DataFrame, value_col: str, out_col: str) -> pd.DataFrame:
    """Rank companies within each quarter, low value gets low percentile.
    Rank outside of ``.apply`` to avoid index/column alignment bugs.
    """
    ranks = panel.groupby('quarter')[value_col].rank(pct=True, na_option='top')
    panel = panel.copy()
    panel[out_col] = (ranks * 100.0).clip(0, 100)
    return panel


def train_logistic(
    X: pd.DataFrame,
    y: pd.Series,
    C: float = 1.0,
    class_weight: str = "balanced",
) -> LogisticRegression:
    model = LogisticRegression(C=C, class_weight=class_weight, max_iter=1000, solver="lbfgs")
    model.fit(X, y)
    logger.info("Logistic trained on %d features, %d samples", X.shape[1], X.shape[0])
    return model


def evaluate_auc(model, X: pd.DataFrame, y: pd.Series) -> float:
    if y.sum() < 2 or len(y) < 10:
        return float("nan")
    probs = model.predict_proba(X)[:, 1]
    return roc_auc_score(y, probs)


def score_panel(panel: pd.DataFrame) -> pd.DataFrame:
    """Demo 1-signal scorer: if exec_depart_flag > 0, lower score."""
    if "exec_depart_flag" in panel.columns:
        panel["talent_score"] = 100.0 - (panel["exec_depart_flag"].fillna(0).clip(0, 10) * 10.0)
    else:
        panel["talent_score"] = 50.0
    return panel
