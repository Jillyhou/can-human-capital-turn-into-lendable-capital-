"""Glassdoor sentiment scraper for pilot companies — explicit missing signal.

For the 5-company pilot, Glassdoor blocks unauthenticated scrapes. This module
explicitly flags `glassdoor_sentiment_missing = 1` to avoid methodologically
unsound median imputation and to measure coverage.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)


def glassdoor_sentiment(panel: pd.DataFrame, root: Path) -> pd.DataFrame:
    cache_path = root / "data/raw/glassdoor/glassdoor_ratings.csv"
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    for ticker in panel["company_id"].unique():
        rows.append(
            {
                "company_id": ticker,
                "gd_rating": float("nan"),
                "gd_ceo_approval": float("nan"),
                "gd_recommend": float("nan"),
                "gd_volume": 0.0,
                "gd_missing": 1.0,
            }
        )

    feat = (
        panel[["company_id", "quarter"]]
        .drop_duplicates()
        .merge(pd.DataFrame(rows), on="company_id", how="left")
    )
    logger.info("Glassdoor sensor explicitly marked missing for pilot roster.")
    return feat[
        [
            "company_id",
            "quarter",
            "gd_rating",
            "gd_ceo_approval",
            "gd_recommend",
            "gd_volume",
            "gd_missing",
        ]
    ]
