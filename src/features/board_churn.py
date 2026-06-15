"""
Board churn feature from SEC 8-K Items 5.02 / 5.03 text.
Scans cached 8-K HTML for director/board-related departure language.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

_BOARD_TURNOVER_PATTERNS = [
    r"\bnot standing for re-election\b",
    r"\bnot standing for reelection\b",
    r"\bdepart(?:ed|ing|s)? from the board\b",
    r"\bleave(?:d|s)? the board\b",
    r"\bresign(?:ed|s|ing)? from the board\b",
    r"\bdirector(?:s)? (?:retire|retiring|retired)\b",
    r"\bretire(?:d|s|ment)? (?:from|as) (?:the )?board\b",
]
_PROXY_KEYWORDS = re.compile(
    r"(?:board of directors|director(?:s)?|nominee(?:s)?|proxy statement)",
    re.I,
)
_TURNOVER_RE = re.compile("|".join(_BOARD_TURNOVER_PATTERNS), re.I)


def board_churn(panel: pd.DataFrame, root: Path) -> pd.DataFrame:
    cache_dir = root / "data/raw/8k"
    subs_dir = root / "data/raw/submissions"
    records = []

    for _, row in panel.iterrows():
        cik = str(row["cik"]).zfill(10)
        quarter = pd.Period(row["quarter"], freq="Q")
        q_start = pd.Timestamp(quarter.start_time)
        q_end = pd.Timestamp(quarter.end_time)
        flag = 0

        sub_path = subs_dir / f"{cik}.json"
        if not sub_path.exists():
            records.append(
                {"company_id": row["company_id"], "quarter": str(quarter), "board_churn_flag": 0}
            )
            continue

        try:
            sub = json.loads(sub_path.read_text())
        except Exception:
            records.append(
                {"company_id": row["company_id"], "quarter": str(quarter), "board_churn_flag": 0}
            )
            continue

        filings = sub.get("filings", {}).get("recent", {})
        forms = filings.get("form", [])
        dates = filings.get("filingDate", [])
        accns = filings.get("accessionNumber", [])
        primary_docs = filings.get("primaryDocument", [])

        for form, dt_str, accn, doc in zip(forms, dates, accns, primary_docs):
            if form != "8-K":
                continue
            try:
                dt = pd.to_datetime(dt_str)
            except Exception:
                continue
            if not (q_start <= dt <= q_end):
                continue
            accn_clean = accn.replace("-", "")
            html_path = cache_dir / f"{cik}__{accn_clean}.html"
            if not html_path.exists():
                continue
            try:
                text = html_path.read_text(errors="ignore")
            except Exception:
                continue
            # Strip tags for text search
            clean = re.sub(r"<[^>]+>", " ", text)
            clean = re.sub(r"\s+", " ", clean).strip()
            if not _PROXY_KEYWORDS.search(clean):
                continue
            if _TURNOVER_RE.search(clean):
                flag = 1
                break

        records.append(
            {"company_id": row["company_id"], "quarter": str(quarter), "board_churn_flag": flag}
        )

    return pd.DataFrame(records)
