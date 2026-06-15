"""Quarter-specific credit distress label builder from cached SEC filings."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

# Hard distress phrases only — no generic single-word noise, no boilerplate-only hits.
_DISTRESS_RE = re.compile(
    "(?:filed for bankruptcy|petition for bankruptcy|involuntary bankruptcy|"
    "commenced (a )?chapter 11|emerged from chapter 11|"
    'missed (a )?(debt |interest )?payment|defaulted on|default on (its )?(debt|bonds?|notes?)|'
    "debt restructuring|restructured (its )?(debt|liabilities)|distressed (exchange |debt)|"
    "inability to pay (debts?|obligations)|"
    "substantial doubt about (its )?ability to continue|"
    'credit rating downgrade(?:d|s)?)|'
    "impairment charge of \\$|"
    r"write[- ]?down of \$",
    re.I,
)

# Safe-harbor / boilerplate contexts that should disqualify a hit.
_EXCLUDE_RE = re.compile(
    "(?:may have a material adverse|could have a material adverse|"
    "subject to the safe harbor|forward-looking statement|risks include|"
    "risks factor|under the securities act|liability of that section)",
    re.I,
)


def _filing_date_for(subs_root: Path, cik: str, accn: str) -> Optional[pd.Timestamp]:
    path = subs_root / f"{cik}.json"
    if not path.exists():
        return None
    try:
        sub = json.loads(path.read_text())
    except Exception:
        return None
    filings = sub.get("filings", {}).get("recent", {})
    for i, a in enumerate(filings.get("accessionNumber", [])):
        if a.replace("-", "") == accn:
            raw = filings.get("filingDate", [])[i]
            try:
                return pd.to_datetime(raw)
            except Exception:
                return None
    return None


def build_credit_event_labels(panel: pd.DataFrame, root: Path) -> pd.DataFrame:
    cache_root = root / "data/raw/8k"
    subs_root = root / "data/raw/submissions"

    rows = []
    for _, row in panel.iterrows():
        cik = str(row["cik"]).zfill(10)
        quarter = pd.Period(row["quarter"], freq="Q")
        label_start = quarter.start_time
        label_end = label_start + pd.offsets.QuarterEnd(1)

        hits = 0
        for path in cache_root.glob(f"{cik}__*.html"):
            try:
                stem = path.stem
                accn = stem.split("__", 1)[1] if "__" in stem else ""
                fd = _filing_date_for(subs_root, cik, accn)
                if fd is None or not (label_start <= fd <= label_end):
                    continue
            except Exception:
                continue
            text = path.read_text(errors="ignore")
            m = _DISTRESS_RE.search(text)
            if not m:
                continue
            context = text[max(0, m.start() - 300) : min(len(text), m.end() + 300)]
            if not _EXCLUDE_RE.search(context):
                hits += 1
        rows.append({
            "company_id": row["company_id"],
            "cik": cik,
            "quarter": str(quarter),
            "is_distress": int(hits >= 1),
            "distress_hits": hits,
        })
    return pd.DataFrame(rows)


