"""Public job postings feature: Indeed / Reed / career-page fallback."""
from __future__ import annotations

import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote_plus
from urllib.request import Request, urlopen
from typing import Optional

import pandas as pd

ROOT = Path('/Users/jilly/Kronos/data/pbmc3k/TalentCreditScore')
CACHE = ROOT / 'data/raw/job_postings'
CACHE.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger(__name__)
AI = re.compile(
    r'(?i)\b(ai|ml|machine learning|deep learning|nlp|computer vision|'
    r'llm|large language|langchain|generative ai|data scientist|ml engineer|'
    r'ai engineer|prompt engineer|artificial intelligence|neural network|'
    r'tensorflow|pytorch|transformers|chatgpt|openai|anthropic|claude|'
    r'bard|gemini|diffusion|stable diffusion|midjourney|rag)\b'
)
JOBS = re.compile(
    r'(?i)\b(job|jobs|position|career|hiring|opening|vacancy|vacancies|'
    r'apply now|join us|we.?re hiring|recruiting|employment|'
    r'work here|opportunities|search our jobs|current openings)\b'
)
CAREERS = {
    'AAPL': 'https://www.apple.com/careers/',
    'ABT': 'https://careers.abbott/',
    'ACN': 'https://www.accenture.com/us-en/careers',
    'ADBE': 'https://www.adobe.com/careers.html',
    'AMD': 'https://www.amd.com/en/careers.html',
    'AMGN': 'https://www.amgen.com/careers/',
    'AMT': 'https://www.americantower.com/careers/',
    'ANET': 'https://www.arista.com/en/careers',
    'AVGO': 'https://www.broadcom.com/company/careers',
    'AXP': 'https://www.americanexpress.com/en-us/careers/',
    'BA': 'https://www.boeing.com/careers/',
    'BAC': 'https://careers.bankofamerica.com/',
    'BMY': 'https://careers.bms.com/',
    'BP': 'https://careers.bp.com/',
    'C': 'https://careers.citi.com/',
    'CAT': 'https://www.caterpillar.com/en/careers.html',
    'COST': 'https://costco.com/careers.html',
    'CRM': 'https://careers.salesforce.com/en-us/',
    'CSCO': 'https://www.cisco.com/c/en/us/about/careers.html',
    'CVX': 'https://careers.chevron.com/',
    'DE': 'https://www.deere.com/en/careers.html',
    'DIS': 'https://www.thewaltdisneycompany.com/careers/',
    'ETN': 'https://www.eaton.com/us/en-us/company/careers.html',
    'F': 'https://careers.ford.com/',
    'FAST': 'https://www.fastenal.com/en/careers',
    'FDX': 'https://www.fedex.com/en-us/careers.html',
    'GE': 'https://www.ge.com/careers',
    'GILD': 'https://www.gilead.com/employment/',
    'GM': 'https://careers.gm.com/',
    'GOOGL': 'https://careers.google.com/',
    'GS': 'https://www.goldmansachs.com/careers/',
    'HON': 'https://www.honeywell.com/us/en/careers',
    'HPQ': 'https://careers.hp.com/',
    'IBM': 'https://www.ibm.com/careers/us-en/',
    'INTC': 'https://www.intel.com/content/www/us/en/jobs/jobs-at-intel.html',
    'INTU': 'https://www.intuit.com/careers/',
    'JNJ': 'https://www.jnj.com/careers',
    'JPM': 'https://careers.jpmorgan.com/',
    'KO': 'https://careers.coca-colacompany.com/',
    'LMT': 'https://www.lockheedmartin.com/en-us/careers.html',
    'LOW': 'https://www.lowes.com/en/careers',
    'MA': 'https://careers.mastercard.com/',
    'MCD': 'https://careers.mcdonalds.com/',
    'MMM': 'https://careers.3m.com/',
    'MRK': 'https://career.merck.com/',
    'MS': 'https://careers.morganstanley.com/',
    'MSFT': 'https://careers.microsoft.com/',
    'NEE': 'https://www.nexteraenergy.com/careers',
    'NFLX': 'https://jobs.netflix.com/',
    'NVDA': 'https://www.nvidia.com/en-in/about-nvidia/careers/',
    'ORCL': 'https://www.oracle.com/careers/',
    'OXY': 'https://www.oxy.com/careers/',
    'PAYX': 'https://www.paychex.com/careers',
    'PEPSI': 'https://careers.pepsico.com/',
    'PFE': 'https://www.pfizer.com/careers',
    'PG': 'https://careers.pg.com/',
    'QCOM': 'https://careers.qualcomm.com/',
    'RTX': 'https://www.rtx.com/careers',
    'SBUX': 'https://careers.starbucks.com/en-us/home/',
    'SCHW': 'https://www.schwabjobs.com/',
    'SPGI': 'https://www.spglobal.com/en/careers.html',
    'T': 'https://careers.att.com/',
    'TGT': 'https://corporate.target.com/careers',
    'TMO': 'https://careers.thermofisher.com/',
    'TMUS': 'https://careers.t-mobile.com/',
    'TSLA': 'https://www.tesla.com/careers',
    'UNH': 'https://careers.unitedhealthgroup.com/',
    'UPS': 'https://careers.ups.com/',
    'V': 'https://careers.visa.com/',
    'VZ': 'https://www.verizon.com/about/careers',
    'WFC': 'https://careers.wellsfargo.com/',
    'WMT': 'https://careers.walmart.com/',
    'XOM': 'https://careers.exxonmobil.com/',
}


def _get(url: str, timeout: int = 20) -> Optional[str]:
    headers = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) '
                       'Chrome/124.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml,'
                  'application/rss+xml,application/json,text/plain,*/*',
    }
    req = Request(url, headers=headers)
    try:
        with urlopen(req, timeout=timeout) as r:
            return r.read(300_000).decode('utf-8', errors='ignore')
    except Exception as exc:
        logger.debug('get failed %s: %s', url, exc)
        return None


def _score(txt: str) -> tuple[float, float]:
    words = re.split(r'\W+', txt)
    n = len(words)
    job_signal = len(JOBS.findall(txt))
    ai_hits = len(AI.findall(txt))
    job_score = min(max(job_signal * 2.5, 0.0), 100.0)
    density = (ai_hits / max(n, 1)) if n else 0.0
    return float(job_score), float(density)


def _indeed(company: str, ticker: str, timeout:int=20) -> Optional[dict]:
    q = quote_plus(f"{company} {ticker}")
    url = f"https://www.indeed.com/rss?q={q}&l="
    xml = _get(url, timeout=timeout)
    if not xml:
        return None
    items = re.findall(r'<item>(.*?)</item>', xml, re.S)
    if len(items) < 5:
        return None
    text = ' '.join(re.sub(r'<[^>]+>', ' ', it) for it in items[:80])
    job_score, density = _score(text)
    return {
        'job_postings': float(len(items)),
        'ai_skill_density': density,
        'source': 'indeed_rss',
        'job_postings_missing': 0.0,
    }


def _reed(company: str, _ticker:str, timeout:int=20) -> Optional[dict]:
    key = os.environ.get('REED_API_KEY') or os.environ.get('REED_KEY')
    if not key:
        return None
    q = quote_plus(company)
    url = f'https://www.reed.co.uk/api/1.0/jobs/search?keywords={q}&results=25'
    req = Request(url, headers={'Authorization': key, 'Accept':'application/json'})
    try:
        with urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read(200_000).decode('utf-8', errors='ignore'))
        results = data.get('results', []) if isinstance(data, dict) else []
        if not results:
            return None
        text = ' '.join((j.get('jobDescription','') + ' ' + j.get('jobTitle',''))
                        for j in results)
        _, density = _score(text)
        return {
            'job_postings': float(len(results)),
            'ai_skill_density': density,
            'source': 'reed_api',
            'job_postings_missing': 0.0,
        }
    except Exception as exc:
        logger.debug('reed %s: %s', _ticker, exc)
        return None


def _career(url: str, timeout:int=20) -> Optional[dict]:
    html = _get(url, timeout=timeout)
    if not html:
        return None
    txt = re.sub(r'<[^>]+>', ' ', html)
    txt = re.sub(r'\s+', ' ', txt)
    if not JOBS.search(txt):
        return None
    job_score, density = _score(txt)
    return {
        'job_postings': job_score,
        'ai_skill_density': density,
        'source': 'career_page',
        'job_postings_missing': 0.0,
    }


def _fetch(ticker: str, company: str) -> dict:
    url = CAREERS.get(ticker)
    hit = _career(url) if url else None
    if hit and hit.get('job_postings', 0) > 0:
        return hit
    hit = _indeed(company, ticker)
    if hit and hit.get('job_postings', 0) > 0:
        return hit
    hit = _reed(company, ticker)
    if hit and hit.get('job_postings', 0) > 0:
        return hit
    slug = re.sub(r'(?i)\b(INC|CORP|CORPORATION|LTD|CO|GROUP|PLC)\b', '', company).strip().lower()
    slug = re.sub(r'[^a-z0-9]+', '', slug) or ticker.lower()
    for try_url in (
        f'https://www.{slug}.com/careers',
        f'https://www.{slug}.com/jobs',
    ):
        hit = _career(try_url)
        if hit and hit.get('job_postings', 0) > 0:
            return hit
    return {
        'job_postings': 0.0,
        'ai_skill_density': 0.0,
        'source': 'miss',
        'job_postings_missing': 1.0,
    }


def job_postings(panel: pd.DataFrame, root: Path) -> pd.DataFrame:
    cache_path = CACHE / 'metrics.parquet'
    if cache_path.exists():
        try:
            cached = pd.read_parquet(cache_path)
            needed = set(panel['company_id'].unique())
            if needed.issubset(set(cached['company_id'].unique())):
                qtrs = panel[['company_id','quarter']].drop_duplicates()
                out = qtrs.merge(cached, on='company_id', how='left')
                return out[['company_id','quarter','job_postings','ai_skill_density','job_postings_missing','source']]
        except Exception:
            pass
    name_map = {str(r['company_id']): str(r.get('name', r['company_id']))
                for _, r in panel[['company_id'] + (['name'] if 'name' in panel.columns else ['company_id'])].drop_duplicates().iterrows()}
    tickers = sorted(panel['company_id'].unique())
    logger.info('job_postings tickers=%d', len(tickers))
    rows = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(_fetch, t, name_map.get(t, t)): t for t in tickers}
        for fut in as_completed(futs):
            rows[futs[fut]] = fut.result()
    df = pd.DataFrame([{'company_id':t, **rows[t]} for t in tickers])
    df.to_parquet(cache_path, index=False)
    qtrs = panel[['company_id','quarter']].drop_duplicates()
    out = qtrs.merge(df, on='company_id', how='left')
    return out[['company_id','quarter','job_postings','ai_skill_density','job_postings_missing','source']]
