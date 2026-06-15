"""Quarterly rebalance scheduler for expanding-window model retraining."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def quarter_snapshots(start_year: int, end_year: int) -> list[pd.Timestamp]:
    snaps = []
    for year in range(start_year, end_year + 1):
        for month, day in [(3, 31), (6, 30), (9, 30), (12, 31)]:
            snaps.append(pd.Timestamp(year=year, month=month, day=day, tz="UTC"))
    return snaps


def training_window(
    snapshot: pd.Timestamp,
    min_start_year: int,
    lookback_years: Optional[int] = None,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    start_year = min_start_year if lookback_years is None else max(min_start_year, snapshot.year - (lookback_years or 0))
    start = pd.Timestamp(year=start_year, month=1, day=1, tz="UTC")
    end = snapshot - pd.offsets.Day(1)
    return start, end


def validation_window(snapshot: pd.Timestamp, months: int = 6) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = snapshot - pd.offsets.MonthEnd(months)
    end = snapshot - pd.offsets.Day(1)
    return start, end


def target_window(snapshot: pd.Timestamp) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = snapshot + pd.offsets.MonthEnd(1)
    end = snapshot + pd.offsets.DateOffset(months=12)
    return start, end
