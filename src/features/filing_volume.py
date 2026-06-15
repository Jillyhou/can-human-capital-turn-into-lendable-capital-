"""8-K / 10-Q filing volume per company-quarter as operational churn proxy."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def filing_volume(panel: pd.DataFrame, root: Path) -> pd.DataFrame:
    subs_root = root / "data/raw/submissions"
    records = []
    for _, row in panel.iterrows():
        cik = str(row["cik"]).zfill(10)
        quarter = pd.Period(row["quarter"], freq="Q")
        q_start = quarter.start_time
        q_end = quarter.end_time
        n_8k = 0
        n_10q = 0
        path = subs_root / f"{cik}.json"
        if not path.exists():
            records.append({
                "company_id": row["company_id"],
                "quarter": str(quarter),
                "n_8k": 0,
                "n_10q": 0,
            })
            continue
        try:
            sub = json.loads(path.read_text())
        except Exception:
            records.append({
                "company_id": row["company_id"],
                "quarter": str(quarter),
                "n_8k": 0,
                "n_10q": 0,
            })
            continue
        filings = sub.get("filings", {}).get("recent", {})
        if not filings:
            records.append({
                "company_id": row["company_id"],
                "quarter": str(quarter),
                "n_8k": 0,
                "n_10q": 0,
            })
            continue
        forms = filings.get("form", [])
        dates = filings.get("filingDate", [])
        for form, dt_str in zip(forms, dates):
            try:
                dt = pd.to_datetime(dt_str)
            except Exception:
                continue
            if q_start <= dt <= q_end:
                if form == "8-K":
                    n_8k += 1
                elif form == "10-Q":
                    n_10q += 1
        records.append({
            "company_id": row["company_id"],
            "quarter": str(quarter),
            "n_8k": n_8k,
            "n_10q": n_10q,
        })
    return pd.DataFrame(records)
