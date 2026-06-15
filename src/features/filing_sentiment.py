"""Quarterly sentiment features from SEC 8-K filings (Items 5.02/5.03)."""
from __future__ import annotations

import json
import logging
import math
import re
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)

_ITEM502_RE = re.compile(r"Item\s+5\.02(.*?)(?:Item\s+\d+\.\d+|Signature)", re.S | re.I)
_ITEM530_RE = re.compile(r"Item\s+5\.03(.*?)(?:Item\s+\d+\.\d+|Signature)", re.S | re.I)

_POSITIVE = {
    "appoint": 2,
    "join": 1,
    "promote": 2,
    "expand": 1,
    "growth": 2,
    "strategic": 1,
    "opportunity": 1,
    "strengthen": 1,
    "enhance": 1,
    "improve": 1,
    "benefit": 1,
    "success": 2,
    "exceed": 2,
    "outstanding": 2,
    "effective": 1,
    "elected": 1,
}
_NEGATIVE = {
    "depart": -2,
    "resign": -2,
    "retire": -2,
    "leave": -1,
    "terminate": -2,
    "restructure": -1,
    "layoff": -2,
    "cost": -1,
    "decline": -1,
    "loss": -2,
    "impair": -2,
    "challenge": -1,
    "difficult": -1,
    "uncertainty": -2,
    "risk": -1,
    "step down": -2,
    "transition": -1,
    "severance": -1,
    "amended": -1,
    "waiver": -1,
}
_EXCLUDE_PHRASES = {
    "may have a material adverse",
    "could have a material adverse",
    "forward-looking statement",
    "safe harbor",
    "risks include",
    "risks factor",
    "under the securities act",
}


def _extract_text(text: str) -> str:
    """Extract and clean text from Items 5.02 or 5.03."""
    chunk = ""
    for pat in (_ITEM502_RE, _ITEM530_RE):
        m = pat.search(text)
        if m:
            chunk = m.group(1)
            break
    if not chunk:
        return ""
    chunk = re.sub(r"<[^>]+>", " ", chunk)
    return re.sub(r"\s+", " ", chunk).strip()


def _score_text(text: str) -> Optional[float]:
    if not text or len(text.strip()) < 40:
        return None
    lowered = text.lower()
    for phrase in _EXCLUDE_PHRASES:
        if phrase in lowered:
            return None
    score = 0.0
    hits = 0
    for word, val in {**_POSITIVE, **_NEGATIVE}.items():
        count = lowered.count(word)
        if count:
            score += val * count
            hits += count
    if hits == 0:
        return 0.0
    raw = score / max(hits, 1)
    return max(-1.0, min(1.0, raw / 2.0))


def filing_sentiment(panel: pd.DataFrame, root: Path) -> pd.DataFrame:
    cache_dir = root / "data/raw/8k"
    subs_dir = root / "data/raw/submissions"
    records = []

    for _, row in panel.iterrows():
        cik = str(row["cik"]).zfill(10)
        quarter = pd.Period(row["quarter"], freq="Q")
        q_start = pd.Timestamp(quarter.start_time)
        q_end = pd.Timestamp(quarter.end_time)

        sub_path = subs_dir / f"{cik}.json"
        filing_dates = []
        if sub_path.exists():
            try:
                sub = json.loads(sub_path.read_text())
                filings = sub.get("filings", {}).get("recent", {})
                for form, date_str, accn in zip(
                    filings.get("form", []),
                    filings.get("filingDate", []),
                    filings.get("accessionNumber", []),
                ):
                    if form != "8-K":
                        continue
                    try:
                        dt = pd.to_datetime(date_str)
                    except Exception:
                        continue
                    if not (q_start <= dt <= q_end):
                        continue
                    accn_clean = accn.replace("-", "")
                    path = cache_dir / f"{cik}__{accn_clean}.html"
                    if path.exists():
                        filing_dates.append((dt, path))
            except Exception:
                pass

        scores = []
        for _, path in filing_dates:
            try:
                text = path.read_text(errors="ignore")
            except Exception:
                continue
            item_text = _extract_text(text)
            s = _score_text(item_text)
            if s is not None:
                scores.append(s)

        if not scores:
            records.append(
                {
                    "company_id": row["company_id"],
                    "quarter": str(quarter),
                    "filing_sentiment_mean": 0.0,
                    "filing_sentiment_min": 0.0,
                    "filing_sentiment_max": 0.0,
                    "filing_sentiment_std": 0.0,
                    "filing_sentiment_count": 0,
                }
            )
        else:
            arr = pd.Series(scores)
            records.append(
                {
                    "company_id": row["company_id"],
                    "quarter": str(quarter),
                    "filing_sentiment_mean": float(arr.mean()),
                    "filing_sentiment_min": float(arr.min()),
                    "filing_sentiment_max": float(arr.max()),
                    "filing_sentiment_std": float(arr.std()),
                    "filing_sentiment_count": float(len(scores)),
                }
            )

    return pd.DataFrame(records)
