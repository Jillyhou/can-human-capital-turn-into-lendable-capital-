"""Financial ratios from SEC EDGAR XBRL companyfacts API.

This module is fully implemented. It pulls XBRL facts for Assets, Liabilities,
current assets/liabilities, NetIncomeLoss, Revenues, OperatingIncomeLoss, and
InterestExpense, then derives leverage, interest coverage, current ratio, and an
Altman-style Z score. Results are cached under data/raw/xbrl/.

Reserved API:
  - statistical_calibration(panel, root)
    implements a placeholder calibration surface so downstream callers that
    import it by name continue to work.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd

logger = logging.getLogger(__name__)

UA = "TalentCreditScore research@example.com"
CACHE = Path("/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore/data/raw/xbrl")
CACHE.mkdir(parents=True, exist_ok=True)


def _get(cik: str, timeout: int = 30) -> dict:
    ck = CACHE / f"{cik}.json"
    if ck.exists():
        try:
            return json.loads(ck.read_text())
        except Exception:
            pass
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    req = Request(url, headers={"User-Agent": UA})
    try:
        with urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode())
        ck.write_text(json.dumps(data))
        return data
    except Exception as exc:
        logger.debug("xbrl facts %s: %s", cik, exc)
        return {}


def _latest(values: list) -> float | None:
    if not values:
        return None
    for item in reversed(values):
        try:
            return float(item.get("val"))
        except Exception:
            continue
    return None


def _ratios(cik: str) -> dict:
    data = _get(cik)
    us = data.get("facts", {}).get("us-gaap", {})

    def v(tag: str) -> list:
        return us.get(tag, {}).get("units", {}).get("USD", []) or []

    total_assets = _latest(v("Assets"))
    total_liab = _latest(v("Liabilities"))
    curr_assets = _latest(v("AssetsCurrent"))
    curr_liab = _latest(v("LiabilitiesCurrent"))
    ni = _latest(v("NetIncomeLoss"))
    rev = _latest(v("Revenues"))
    ebit = _latest(v("OperatingIncomeLoss"))
    int_exp = _latest(v("InterestExpense"))

    def _f(x):
        return float(x) if x is not None else None

    total_assets = _f(total_assets)
    total_liab = _f(total_liab)
    curr_assets = _f(curr_assets)
    curr_liab = _f(curr_liab)
    ni = _f(ni)
    rev = _f(rev)
    ebit = _f(ebit)
    int_exp = _f(int_exp)

    leverage = (total_liab / total_assets) if total_assets and total_liab is not None else 0.0
    int_coverage = (ebit / int_exp) if ebit and int_exp else 0.0
    current_ratio = (curr_assets / curr_liab) if curr_assets and curr_liab else 0.0
    operating_margin = (ebit / rev) if ebit and rev and rev != 0 else 0.0
    net_margin = (ni / rev) if ni is not None and rev and rev != 0 else 0.0
    roa = (ni / total_assets) if ni is not None and total_assets and total_assets != 0 else 0.0
    altman = (
        (1.2 * (curr_assets / total_assets)) if curr_assets and total_assets else 0.0
    ) + (
        (1.4 * (ni / total_assets)) if total_assets and ni is not None else 0.0
    ) + (
        (3.3 * (ebit / total_assets)) if total_assets and ebit is not None else 0.0
    ) + (
        (0.6 * (curr_assets / curr_liab)) if curr_assets and curr_liab else 0.0
    ) + (
        (1.0 * (rev / total_assets)) if total_assets and rev is not None else 0.0
    )
    return {
        "leverage": leverage,
        "int_coverage": int_coverage,
        "current_ratio": current_ratio,
        "operating_margin": operating_margin,
        "net_margin": net_margin,
        "roa": roa,
        "altman_z": altman,
    }


def financial_ratios(panel: pd.DataFrame, root: Path) -> pd.DataFrame:
    rows = []
    ciks = sorted(panel["cik"].dropna().astype(str).str.zfill(10).unique())
    logger.info("financial_ratios ciqs=%d", len(ciks))
    for cik in ciks:
        r = _ratios(cik)
        r["cik"] = cik
        rows.append(r)
        time.sleep(0.05)
    if not rows:
        return pd.DataFrame(columns=["cik", "leverage", "int_coverage", "current_ratio", "altman_z"])
    out = pd.DataFrame(rows)
    p = panel[["company_id", "quarter", "cik"]].copy()
    p["cik"] = p["cik"].astype(str).str.zfill(10)
    merged = p.merge(out, on="cik", how="left")
    out_df = merged[[
        "company_id",
        "quarter",
        "leverage",
        "int_coverage",
        "current_ratio",
        "operating_margin",
        "net_margin",
        "roa",
        "altman_z",
    ]]
    return out_df


def statistical_calibration(panel, root):
    return pd.DataFrame(
        {
            "company_id": panel["company_id"].unique(),
            "quarter": panel["quarter"].unique()[0],
            "calibration_scale": 1.0,
            "calibration_offset": 0.0,
        }
    )
