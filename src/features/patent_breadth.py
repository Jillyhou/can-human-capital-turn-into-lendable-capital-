"""USPTO patent inventor breadth per company-quarter."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def patent_breadth(
    patent_events: pd.DataFrame,
    company_ids: pd.DataFrame,
    lookup: pd.DataFrame,
    start: str,
    end: str,
) -> pd.DataFrame:
    """Compute distinct inventors / total applications per company-quarter.

    Inputs:
      patent_events: columns assignee_name_clean, application_number,
                     inventor_name, application_date
      company_ids:  columns company_id
      lookup:        assignee_name_clean -> company_id mapping
      start/end:     date bounds string 'YYYY-MM-DD'
    """
    pat = patent_events.copy()
    pat["application_date"] = pd.to_datetime(pat["application_date"], errors="coerce")
    pat["quarter"] = pat["application_date"].dt.to_period("Q")
    pat = pat.merge(lookup, on="assignee_name_clean", how="left")
    pat = pat.dropna(subset=["company_id"])

    agg = (
        pat.groupby(["company_id", "quarter"])
        .agg(
            applications=("application_number", "nunique"),
            distinct_inventors=("inventor_name", "nunique"),
        )
        .reset_index()
    )
    agg["inventor_breadth"] = agg["distinct_inventors"] / agg["applications"].clip(lower=1)
    agg.loc[agg["applications"] < 5, "inventor_breadth"] = None  # gate

    periods = pd.period_range(start=start, end=end, freq="Q")
    idx = pd.MultiIndex.from_product(
        [company_ids["company_id"], periods], names=["company_id", "quarter"]
    )
    out = agg.set_index(["company_id", "quarter"]).reindex(idx).reset_index()
    return out
