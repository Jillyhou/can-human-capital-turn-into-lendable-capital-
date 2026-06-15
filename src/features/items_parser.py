"""Placeholder parser for 8-K Items. Returns text chunk from cached HTML when present."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

_ITEM502_RE = re.compile(r"Item\s+5\.02(.*?)(?:Item\s+\d+\.\d+|Signature)", re.S | re.I)
_ITEMS_RE = re.compile(r"Item\s+5\.(?:02|03)(.*?)(?:Item\s+\d+\.\d+|Signature)", re.S | re.I)
_EXEC_TURNOVER_RE = re.compile(
    r"(?:resign(?:ed|ation|s)?|"
    r"depart(?:ed|ure|ing|s)?|"
    r"retire(?:d|ment|s|ing)?|"
    r"step(?:s)? (?:down|away)|"
    r"leave(?:s|d|ing)?|"
    r"ceo|chief executive|president|officer)",
    re.I,
)


def parse_items(html_path: Path) -> str:
    text = ""
    try:
        text = html_path.read_text(errors="ignore")
    except Exception:
        return ""
    m = _ITEMS_RE.search(text)
    if not m:
        return ""
    chunk = m.group(1)
    chunk = re.sub(r"<[^>]+>", " ", chunk)
    return re.sub(r"\s+", " ", chunk).strip()


def depart_flag_for_cik(cik: str, root: Path) -> int:
    cache_dir = root / "data/raw/8k"
    subs_path = root / "data/raw/submissions" / f"{cik}.json"
    if not subs_path.exists():
        return 0
    try:
        sub = json.loads(subs_path.read_text())
    except Exception:
        return 0
    filings = sub.get("filings", {}).get("recent", {})
    forms = filings.get("form", [])
    dates = filings.get("filingDate", [])
    accns = filings.get("accessionNumber", [])
    primary_docs = filings.get("primaryDocument", [])
    for form, dt_str, accn, doc in zip(forms, dates, accns, primary_docs):
        if form != "8-K":
            continue
        accn_clean = accn.replace("-", "")
        html_path = cache_dir / f"{cik}__{accn_clean}.html"
        if not html_path.exists():
            continue
        chunk = parse_items(html_path)
        if not chunk:
            continue
        if _EXEC_TURNOVER_RE.search(chunk):
            return 1
    return 0

