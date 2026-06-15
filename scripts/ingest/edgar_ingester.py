"""SEC EDGAR company metadata & 8-K bulk ingestion.

Data path:
- data/raw/submissions/              -> per-CIK submission JSON cache
- data/raw/8k/                       -> raw 8-K filings (HTML)
- data/interim/company_meta.parquet  -> CIK, ticker, exchange, SIC, name
"""
from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path
from typing import Optional

import pandas as pd
import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))

try:
    from config import load_config
except ImportError:  # pragma: no cover
    from edgar_ingester import load_config  # type: ignore[no-redef]

logger = logging.getLogger(__name__)

SEC_API = "https://data.sec.gov"
COMPANY_TICKERS = "https://www.sec.gov/files/company_tickers.json"
HEADERS = {"User-Agent": "TalentCreditScore research@example.com"}
RATE = 0.12


def _get(url: str, params: Optional[dict] = None) -> requests.Response:
    time.sleep(RATE)
    return requests.get(url, headers=HEADERS, params=params, timeout=60)


def _load_config_filters() -> dict:
    cfg = load_config()
    return (
        cfg.get("universe", {})
        if isinstance(cfg, dict)
        else {}
    )


def load_universe_cfg() -> dict:
    return _load_config_filters()


def fetch_company_tickers(cache: Path) -> pd.DataFrame:
    cache.parent.mkdir(parents=True, exist_ok=True)
    if cache.exists():
        data = json.loads(cache.read_text())
    else:
        resp = _get(COMPANY_TICKERS)
        resp.raise_for_status()
        data = resp.json()
        cache.write_text(json.dumps(data))
    rows = []
    for _, info in data.items():
        rows.append(
            {
                "cik": str(info["cik_str"]).zfill(10),
                "ticker": info["ticker"],
                "name": info["title"],
            }
        )
    return pd.DataFrame(rows)


def fetch_submission_json(cik: str, cache_dir: Path) -> dict:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"{cik}.json"
    if path.exists():
        return json.loads(path.read_text())
    url = f"{SEC_API}/submissions/CIK{cik}.json"
    resp = _get(url)
    resp.raise_for_status()
    path.write_text(resp.text)
    return resp.json()


def extract_8k_events(cik: str, meta: dict, start: str, end: str) -> list[dict]:
    events: list[dict] = []
    filings = meta.get("filings", {}).get("recent", {})
    forms = filings.get("form", [])
    dates = filings.get("filingDate", [])
    accns = filings.get("accessionNumber", [])
    primary_docs = filings.get("primaryDocument", [])
    for form, date, accn, primary_doc in zip(forms, dates, accns, primary_docs):
        if form != "8-K" or not (start <= date <= end):
            continue
        accn_clean = accn.replace("-", "")
        primary = primary_doc or "index.htm"
        events.append(
            {
                "cik": cik,
                "form": form,
                "filing_date": date,
                "accession_number": accn_clean,
                "primary_document": primary,
                "url": (
                    f"https://www.sec.gov/Archives/edgar/data/"
                    f"{int(cik)}/{accn_clean}/{primary}"
                ),
            }
        )
    return events


def save_8k_raw(events: list[dict], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for ev in events:
        accn = ev["accession_number"]
        path = out_dir / f"{ev['cik']}__{accn}.html"
        if path.exists():
            continue
        try:
            resp = _get(ev["url"])
            resp.raise_for_status()
            path.write_text(resp.text, encoding="utf-8", errors="ignore")
        except Exception as exc:  # pragma: no cover - network/skip
            logger.warning("download failed %s: %s", ev["url"], exc)


def filter_universe(tickers: pd.DataFrame) -> pd.DataFrame:
    cfg = load_universe_cfg()
    df = tickers.copy()
    if cfg.get("exchanges"):
        df = df[df["ticker"].astype(str).ne("")]
    # CIK length guard forces 10-char zero-padded strings.
    df["cik"] = df["cik"].astype(str).str.zfill(10)
    return df.reset_index(drop=True)


def pickle_sample_companies(tickers: pd.DataFrame, out: Path, n: int = 20) -> pd.DataFrame:
    sample = tickers.head(n).copy()
    out.parent.mkdir(parents=True, exist_ok=True)
    sample.to_parquet(out, index=False)
    return sample
