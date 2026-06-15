"""Credit distress label construction.

Event types (free, high-confidence):
- DELIST_BANKRUPTCY: Form 15-12G / 25 + PACER/data.gov bankruptcy seed + 8-K keywords
- EQUITY_OPER_CRASH: quarterly return < -40% in 1 quarter, not market-wide,
  LLM-classified from 8-K text + news as operational.

Timeline:
- snapshot_date: t
- label_window: t+1 month to t+12 months
- label_assigned: t+13 months
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

try:
    from talent_credit_score.config import load_config
except ImportError:  # pragma: no cover
    from config import load_config  # type: ignore[no-redef]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DistressEvent:
    company_id: str
    snapshot_date: pd.Timestamp
    event_types: list[str]
    event_date: Optional[pd.Timestamp]
    is_distress: int
    censored: bool
    review_status: str
    evidence: str


def build_quarter_snapshots(start_year: int, end_year: int) -> list[pd.Timestamp]:
    snaps: list[pd.Timestamp] = []
    for yr in range(start_year, end_year + 1):
        for m, d in [(3, 31), (6, 30), (9, 30), (12, 31)]:
            snaps.append(pd.Timestamp(year=yr, month=m, day=d, tz="UTC"))
    return snaps


def window_bounds(snapshot: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = snapshot + pd.offsets.DateOffset(months=1) + pd.offsets.MonthEnd(0)
    end = snapshot + pd.offsets.DateOffset(months=12)
    return start, end


def censor_rule(events: pd.DataFrame, snapshot: pd.Timestamp) -> pd.Series:
    """Placeholder for acquisition/spinoff/delisting censoring logic."""
    # Will be implemented after universe + 8-K ingest is in place.
    return pd.Series(False, index=events.index, name="censored")


def attach_equity_crash_label(
    returns_q: pd.DataFrame,
    market_return_q: pd.Series,
    llm_fp: str,
    human_review_path: str,
) -> pd.DataFrame:
    """
    returns_q: company_id x snapshot_date with 1-quarter returns.
    market_return_q: S&P 500 1-quarter returns index by snapshot_date.
    """
    out: list[DistressEvent] = []
    threshold = -0.40
    market_threshold = 0.15

    for company_id, row in returns_q.iterrows():
        for snapshot_date, ret in row.items():
            snap = pd.Timestamp(snapshot_date)
            if pd.isna(ret):
                continue
            if ret <= threshold and (market_return_q.get(snap, 0) or 0) > -market_threshold:
                # Trigger — classify using cached LLM output; positives
                # are saved for human review.
                evidence = llm_operational_classification(company_id, snap)
                if evidence:
                    out.append(
                        DistressEvent(
                            company_id=company_id,
                            snapshot_date=snap,
                            event_types=["EQUITY_OPER_CRASH"],
                            event_date=snap,  # placeholder to end of quarter
                            is_distress=1,
                            censored=False,
                            review_status="pending",
                            evidence=evidence,
                        )
                    )
    return pd.DataFrame([e.__dict__ for e in out])


def llm_operational_classification(company_id: str, snapshot: pd.Timestamp) -> Optional[str]:
    # Placeholder; replace with actual constrained LLM or cached result.
    return None
