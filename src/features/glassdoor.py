"""Glassdoor sentiment feature placeholder.

Real implementation requires either:
- Glassdoor official API (paid)
- Web scraping with rotating proxies/headless browser

For pilot, we return a zero feature. Replace the body of `glassdoor_sentiment`
when you have an extraction pipeline.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def glassdoor_sentiment(panel: pd.DataFrame, root: Optional[Path] = None) -> pd.DataFrame:
    """Placeholder: returns zero-filled Glassdoor feature.

    Columns: company_id, quarter, glassdoor_sentiment_score
    """
    quarters = sorted(panel["quarter"].unique().tolist())
    rows = []
    for company_id in panel["company_id"].unique():
        for quarter in quarters:
            rows.append({
                "company_id": company_id,
                "quarter": quarter,
                "glassdoor_sentiment_score": 0.0,
            })
    return pd.DataFrame(rows)
