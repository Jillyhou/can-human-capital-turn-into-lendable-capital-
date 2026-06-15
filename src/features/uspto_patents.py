"""USPTO patent assignee cleaning and quarterly inventor breadth feature."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def build_assignee_lookup(
    sec_names: pd.DataFrame,
    min_score: int = 85,
    limit: int = 3,
) -> pd.DataFrame:
    """
    sec_names: columns [company_id, cik, company_name]
    Returns assignee_name -> company_id mapping candidate table.
    """
    options = dict(zip(sec_names["company_name"].str.lower(), sec_names["company_id"]))
    logger.info("Building USPTO assignee->company lookup for %d names", len(options))
    mapped: list[dict] = []
    raise NotImplementedError(
        "Fuzzy mapping pass requires dedicated offline batch. "
        "Use scripts/transform/build_uspto_lookup.py."
    )
    return pd.DataFrame(mapped)


def quarterly_patent_breadth(
    patent_events: pd.DataFrame,
    company_ids: pd.DataFrame,
    lookup: pd.DataFrame,
    start: str,
    end: str,
) -> pd.DataFrame:
    """
    Compute, per company-quarter, the ratio of distinct active inventors to
    total applications. We only keep companies with >= 5 applications in the
    rolling window to avoid denominator instability.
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
