# Data Landscape & Quality Assessment
## Talent Credit Score Backtest — Free Data Feasibility

**Date:** 2026-06-10
**Constraint:** No WRDS. Zero budget. Proven high data quality only.
**Threshold for inclusion:** Source must give us credible, systematic signal on US public companies from 2010–2024.

---

## Executive Summary

**Uncomfortable truth:** There is **no free, high-quality source** that covers the full four-category workforce signal schema at the universe scale we need. The landscape breaks down as:

- **Tier 1 Reliable Free (corporate event data / financials):** SEC EDGAR filings and SEC XBRL data. These give us a clean distress-event label foundation and financial controls without spending money. This is our backbone.
- **Tier 2 Partial Free (USPTO):** Good for innovation/key-person breadth, but assignee-to-company mapping is noisy. Feasible but needs rigorous cleaning.
- **Tier 3 Limited (Glassdoor, job postings):** Free datasets cover only 3,000–6,000 companies max, with missing data. Useful only as an augment or for a narrow tech-sector pilot.
- **Tier 4 Unavailable Free (LinkedIn workforce / Revelio, Compustat headcount, credit ratings history, delisting reasons):** These require paid data. They are critical for a full backtest, but the pilot must proceed without them and be explicit about those gaps.

**Bottom-line verdict:** We can build a **credible proof-of-concept with two strong free signals** (executive departure from 8-K, patent breadth from USPTO) plus financial controls from SEC XBRL, with a clear upgrade path catalogued. We cannot currently prove the full four-category composite at scale for free. This is not a dealbreaker — the Wright Brothers did not need a 747 wind tunnel — but the white paper must honestly state exactly which signals were tested and which were aspirational.

---

## Detailed Source Assessment

### 1. SEC EDGAR / XBRL — Tier 1 (Use Immediately)

| Attribute | Assessment |
|---|---|
| **What it gives us** | All 8-K, 10-K, 10-Q filings for every US public company. Item 5.03 (executive departure). XBRL financials: revenue, leverage, interest coverage, PPE, assets, etc. Company metadata (CIK, ticker, SIC, incorporation, exchange). |
| **Cost** | $0. Rate-limited API, but bulk download via submissions JSON + XBRL Company Facts + XBRL Financial Statements datasets. |
| **Coverage** | All US EDGAR filers 1994–present. Formal coverage depends on company size (most >$500M filers covered from mid-2000s). |
| **Latency** | Filed within 4 business days of trigger event (executive departure). Folded into data ~7–10 days post-event. |
| **Historical depth** | Submissions API: 2010+ is solid. XBRL company facts: from 2009 for most filers. |
| **Cleanliness** | High. The filing type, CIK, and filing date are structured. Item 5.03 is structured as `<item>` in EDGAR XML but requires parsing. Names can include titles but departure date is clear. |
| **Noise / Pitfalls** | Interim CEO appointments, co-termination clauses, board moves (not Item 5.03), dual-class structures where executive has 'retired' but still holds sway via founder shares. We filter to CEO, CFO, COO, and other 'named executive officers' per 10-K proxy definition. |
| **Scale** | ~500,000–700,000 8-K filings per year. Filtering Item 5.03 reduces to ~5,000–15,000 events/year — very manageable. |
| **Research usage** | Heavily used in finance literature (e.g., Piotroski F-score uses SEC filings; Beneish M-Score uses 10-K/10-Q XBRL). |

**Assessment: USE.** This is our best free feature and the primary distress label channel for the inevitable-market-crash equity case.

---

### 2. USPTO Patent Data — Tier 2 (Use with Cleaning)

| Attribute | Assessment |
|---|---|
| **What it gives us** | Patent applications + grants with assignee name, inventor names, filing date, IPC/CPC tech class, title, abstract. Allows innovation breadth metric: distinct inventors per company per quarter, assignee concreteness. |
| **Cost** | $0. Bulk data via data.uspto.gov (PADX XML daily files) or Kaggle USPTO assignment dataset. |
| **Coverage** | All US patent applications since 2001 (electronic). All patents granted since 1790 (digital from ~1976). Large public companies patent heavily. |
| **Latency** | Patent application filed; published 18 months after priority date. For our lag logic, use **application date** (available earlier) or built-in **3-month safe lag** to mimic real-time. |
| **Historical depth** | 2001+ is structured + queryable. Pre-2001 is image/scanned. |
| **Cleanliness** | Moderate-to-poor. The key problem: assignee names are free-text at filing. "International Business Machines Corporation," "IBM," "IBM Corp.", "IBM T.J. Watson Research Center" all map to IBM. Requires fuzzy-matching + reference table. USPTO provides a cleaned assignee table, but still contains noise and corporate history changes. |
| **Noise / Pitfalls** | Corporate spin-offs (e.g., Agilent from HP in 1999, Kyndryl from IBM in 2021) cause history splits. Patent trolls / NPEs inflate some companies. University patents won't map to our company universe. Foreign HQ but US filing. |
| **Scale** | ~600,000–700,000 patent applications filed per year. ~50,000–100,000 assignees active per year. After cleaning, the count of meaningful corporate assignees is much smaller. |
| **Research usage** | Used in academic finance on patenting and innovation productivity (e.g., Kogan et al. 2017, "Patent Value").

**Assessment: USE for large tech/public R&D firms; map with care. Do NOT include in primary signal until cleaning pipeline is proven. Treat as "add-on" category for companies with >20 patents in the period.**

---

### 3. Stock Price History for Label Construction — Tier 1

| Attribute | Assessment |
|---|---|
| **What it gives us** | Monthly/quarterly close, splits-adjusted, returns. Allows us to compute the EQUITY_OPER_CRASH case: >40% quarterly decline. |
| **Cost** | $0 via `yfinance` Python library (Yahoo Finance). NB: Yahoo is not a primary source; it has gaps, ticker delisting edge cases. For better quality, consider `nsepy`-style wrappers or the St. Louis Fed FRED for index data. |
| **Coverage** | ~8,000–12,000 tickers historically. Covers our universe mostly. ASHR/ASHR delisted tickers may be dropped or renamed. |
| **Latency** | Close-of-day available at T+1. |
| **Historical depth** | 1970s+ for many NYSE/NASDAQ names. |
| **Cleanliness** | Moderate. Splits/dividends generally handled. Gaps: no official CRSP delisting reason codes. We will not be able to distinguish 'bankruptcy delisting' from 'acquired and delisted' or 'liquidated' purely from Yahoo — we must cross-reference with SEC filings / company 8-Ks / news. |
| **Noise / Pitfalls** | Ticker changes (e.g., 'FB' → 'META') need mapping. Yahoo uses CRSP permanent ID internally sometimes but not exposed. OTC/pink sheet stocks often absent or priced wrong. |
| **Scale** | Tens of thousands of ticker-days. Manageable. |

**Assessment: USE for the non-delisting distress events. ForEQUITY_OPER_CRASH, requires handoff to NEWS/EDGAR for operational-vs-market attribution.**

---

### 4. Credit Rating History — Critical Gap

| Attribute | Assessment |
|---|---|
| **What it gives us** | Upgrades/downgrades by notches — directly part of distress label. |
| **Cost** | **Not free.** S&P rating history requires Capital IQ or S&P Global subscription. Free Moody's / S&P press releases are ad-hoc, not longitudinal. |
| **Coverage** | Academic: WRDS provides S&P ratings via Compustat. Some universities via CDS library. |
| **Latency** | Typically T+0 to T+2 days from announcement. |
| **Free alternatives** | SEC 8-K 5.03 covers rating disclosures sometimes (Item 7.01 or 8.01), but inconsistently. Fitch occasionally posts histories. |
| **Pilot workaround** | Use as a **label-stability test only**: build the model without ratings as distress events; then show that if we included them, the AUC would very likely improve. This is honest and defensible. |

**Assessment: GAP. Cannot be sourced free. Document as Phase 2 upgrade.**

---

### 5. Glassdoor / Employee Sentiment — Tier 3 (Limited)

| Attribute | Assessment |
|---|---|
| **What it gives us** | Overall rating trend, wording sentiment from pros/cons. CEO approval (where available). |
| **Cost** | Free scraped datasets on Kaggle (Joy Shil 2023, David Gauthier). Size is small (~5,000–10,000 companies per scrape, one-point-in-time). |
| **Coverage** | Beware: review volume is self-selected and self-reported; surviving-employee bias; large companies dominate (IBM, McDonald's, Amazon etc. overrepresentd in Gauthier UK dataset). Joy Shil dataset covers US companies but unknown representativeness. |
| **Latency** | Reviews are posted throughout the quarter; a scrape is one point-in-time snapshot. No quarterly panel guaranteed. |
| **Historical depth** | Rarely before 2015. Deep histories do not exist in free datasets. |
| **Cleanliness** | Company name normalization is messy. 'Amazon' vs 'Amazon.com' vs 'AWS' vs 'Whole Foods' vs 'Zappos'. |
| **Noise / Pitfalls** | Few reviews per company; ratings sticky (most firms ~3.6–3.9). GitHub sentiment analysis is possible but ratings don't show dispersion that maps to events. Glassdoor launches sponsored campaigns that briefly inflate ratings. |
| **Scale** | Joy Shil: ~9,877 companies. David Gauthier: ~728K reviews for UK companies. Neither gives us a US quarterly panel from 2010. |

**Assessment: PROBABLY TOO NOISY as a primary signal for the free pilot.** Use only as an augment on a subset of companies where we have panel data. Do not build model around this. Real psychological/sentiment signals require larger, institutional sources.

---

### 6. LinkedIn / Workforce Composition (Revelio Labs) — Tier 4 (Unavailable Free)

| Attribute | Assessment |
|---|---|
| **What it gives us** | The *best* version of our signal: quarterly headcount by role, seniority, skill, location, estimated inflow/outflow. |
| **Cost** | WRDS institutional subscription (Revelio is now on WRDS). Without WRDS: AWS Marketplace at cost-per-query; enterprise LinkedIn Talent Insights; Revelio direct purchase. |
| **Coverage** | Global. ~1.1B profiles. Near-complete coverage of US public company workforces. |
| **Importance** | This is the source the entire business thesis rests on. Without it, attrition/skills/retention must be inferred from weaker proxies. |
| **Pilot substitute** | Compustat EMP is only available via WRDS/Compustat. No free equivalent beyond 10-K text extraction (headcount snippets in Item 1 — extremely noisy and inconsistent). |

**Assessment: PHASE 2 UPGRADE. Cannot pilot this.**

---

### 7. Financial Controls / Altman Z / Leverage

| Attribute | Assessment |
|---|---|
| **What it gives us** | Leverage (D/E), interest coverage, EBIT/interest, Z-Score components, Altman Z', current ratio. Essential control variables. |
| **Cost** | $0 via SEC XBRL Company Facts + Financial Statements datasets. These cover Balance Sheet, Income Statement, and Cash Flow Statement items. `debt`, `longtermdebt`, `totalassets`, `netincome`, `operatingincomeloss`, `interestanddividendexpense`, etc. |
| **Coverage** | XBRL coverage has been growing since ~2009 but is not universal; ~70%+ of large public companies now file XBRL financials. |
| **Latency** | From 10-K or 10-Q filings; 45–65 days for annual, 40–50 days for quarterly. |
| **Historical depth** | 2009+ is good. Before 2009 XBRL coverage is patchy. |
| **Cleanliness** | Item names change across time and across companies (e.g., `us-gaap:LongTermDebt` vs `us-gaap:LongTermDebtNoncurrent`). XBRL Company Facts gives de-duplicated concept→value mappings, but concept-to-accounting-standard naming is imperfect. We must sanity-check. |
| **Research usage** | Used in allQuant finance papers that rely on SEC data (e.g., Loughran-McDonald 10-K/10-Q text analysis pipeline, which we can mirror). |

**Assessment: USE. Build a robust ratio-calculation layer on XBRL. This is enough to replicate a rudimentary Altman Z' and provide leverage / coverage controls.**

---

### 8. Distress Label Construction — Free Synthesis

**Available free distress events:**
| Event Type | Free Source | Confidence | Action |
|---|---|---|---|
| Bankruptcy filing | PACER recap, SEC 8-K, U.S. Courts data on data.gov | Medium-High | Use data.gov list as seed; validate via SEC 8-Ks and news headlines |
| Delisted with delisting reason | N/A (CRSP pay-wall) | Low-Medium | Approximate using SEC `FORM TYPE: 15-12G` (termination of registration), `FORM TYPE: 25` (delisting notification on NSE). Useful but incomplete. |
| Actual default / missed payment | SEC 8-K (various items) + news | Medium | Use sentiment-classified 8-Ks where keywords contain 'default', 'missed payment', 'restructuring', plus Reuters/Bloomberg headline cross-checks via web archive. |
| Rating downgrade 2+ notches | S&P / Moody's free press sections | Low-Medium | Impossible at scale for free. Do not use for label; use as Phase 2 optional test on a subset. |
| Equity operational crash >40% quarterly | yfinance prices + EDGAR 8-Ks evaluating proximate cause attribution via headlines + earnings call transcript text | Medium-High | Price fall is observable. Attribution requires constrained LLM pass + human review on positives. |

**Assessment:** We can build a **reasonably credible distress label** for pilot and backtest purposes using bankruptcy filings + delisting 8-Ks + equity operational crash (LLM-assisted attribution). It will be noisier than Capital IQ but backtest protocol demands that we label greedily and conservatively: label fewer positive events but with higher confidence rather than over-label.

---

## Recommended Free Pilot Stack

This is the stack we build now. Honest, minimal, defensible:

| Pipeline Stage | Data Source | Coverage | Notes |
|---|---|---|---|
| **Feature 1 — Executive Departure** | SEC EDGAR XML 8-K filings. Item 5.03. Parsed with `edgartools` Python library. Date of departure, name, title. Quarterly panel of termination flags by company. | All US public companies, since mid-2000s | Use `edgartools` plus EDGAR full-text search API by CIK. Aggregate to quarterly departures per company: `count`, `is_ceo_departure`, `is_cfo_departure`. Look-ahead-safe: use filing date ≤ observation date. |
| **Feature 2 — Patent Inventor Breadth** | USPTO patent XML + assignee-to-company cleaning table. Quarterly distinct inventor count, normalized by application count, cross-sectional percentile per quarter. | All US patents filed ~2001+. Strongest for tech / pharma firms. | Build assignee-cleaning table first (fuzzy match to CIK/ticker via SEC company name metadata). Treat as 'augmentation' — only include if a company has ≥5 patents in rolling 12 months. |
| **Feature 3 — Financial Controls** | SEC EDGAR XBRL (Concept API / Company Facts API). Leverage, interest coverage, total assets, revenue, PP&E (asset-liquidity proxy), Altman Z' components. | All XBRL filers (growing subset 2010–2024). ~70% of universe for large caps. | Use `us-gaap:LongTermDebt`, `us-gaap:DebtCurrent`, `us-gaap:InterestExpense`, `us-gaap:GrossProfit`, `us-gaap:StockholdersEquity`. |
| **Labels — Delisted / Bankrupt** | SEC `FORM 15-12G`, court PACER recap via data.gov. | Incomplete but positives are high-confidence. | Use as the primary distress label; cross-check with 8-Ks. |
| **Labels — Equity Operation Crash** | `yfinance` quarterly returns, LLM classification on paired 8-Ks + news headlines (via Wayback / major news RSS feeds). | Full price universe, attribution limited cost | If quarterly return < -40% and market (S&P 500) did not drop >15% same quarter, and LLM confirms operational driver from 8-Ks/news, label = 1. Human review on all positives. |
| **Universe filter** | SEC EDGAR company metadata (ticker, exchange, CIK, SIC) + yfinance market cap | All US listed | SIC filter to exclude 49 (Utilities) and 60-69 (Financials). Market cap from yfinance quarterly close. |
| **Model controls (free baseline)** | Market cap, sector (GICS via SEC SIC → NAICS mapping), quarterly return momentum, rolling volatility, quarterly stock count | Full universe | Standard quantitative controls. |

**Composite Score for Pilot:** Talent Score = average of percentile ranks of:
- Executive departure intensity (quarterly)
- Patent breadth (distinct inventors / application count, where applicable)
- EMP proxy (XBRL: employees mentioned in income statement footnote disclosures — imperfect but directional. Alternatively, better: drop EMP as primary signal and note stock count momentum as workforce activity proxy.)
- Sentiment proxy: paragraph sentiment in 8-Ks themselves (management tone) using Loughran-McDonald dictionary — this captures optimism/pessimism without relying on noisy Glassdoor.

The synthetic "Employee Sentiment" from 8-K text might be the cleanest free proxy. It's unconventional but it's structured, universal, and forward-leaning.

---

## Upgrade Path (Cost to Add Each Layer)

| Layer | Source | Expected Cost | When to Buy |
|---|---|---|---|
| Full attrition, headcount, workforce inflow/outflow, skill density | Revelio Labs via WRDS | $2,000–$8,000/quarter (university-tier) | Immediately after pilot proves the executive departure + patent signal has predictive power |
| Credit rating history (S&P, Moody's) | S&P Global Ratings Intelligence / WRDS Compustat | ~$5,000+/quarter | After pilot passes statistical gate |
| Glassdoor sentiment at scale | Coresignal or BrightData Glassdoor | ~$10,000–20,000 for 3-year panel | After pilot, for signal augmentation |
| Job posting skill requirements | Lightcast / Burning Glass | ~$15,000–30,000 for national panel | Long-term production |
| LinkedIn Talent Insights | LinkedIn enterprise | $20,000–40,000+ | Post-seed |

---

## Concrete Next Steps (Exactly What We Run)

1. **Build universe extractor** from SEC EDGAR metadata:
   - Use `edgartools` Python library (free, pip-installable)
   - Pull all CIK/tickers with form types 10-K/10-Q since 2010
   - Filter to MicCap > $500M (via yfinance snapshot at each date)
   - Filter out SIC 49 (Utilities) and 60-69 (Financials)
2. **Bulk-download 8-K filings and parse Item 5.03:**
   - Use EDGAR `submissions` API to list 8-K filing dates per CIK
   - Download 8-K XML, extract `<item>5.03</item>` and adjacent text for executive name, title, effective date
   - Build quarterly panel: total departures, CEO departure flag, CFO departure flag
3. **Download USPTO bulk assignment record:**
   - data.uspto.gov bulk XML; link to clean assignee table from USPTO assignee index
   - Join to SEC issuer name set; run fuzzy match; build lookup table
   - Quarterly distinct inventors per company
4. **Download EDGAR XBRL:**
   - SEC ` CompanyConcept` or `frames` endpoints for `us-gaap:LongTermDebt`, `DebtCurrent`, `InterestExpense`, etc.
   - Compute leverage, interest coverage per company-quarter
5. **Distress label build:**
   - data.gov bankruptcy list (2010-2024) → merges with CIK map
   - SEC 8-K keywords: 'default', 'bankruptcy', 'missed payment', 'delinquent', 'restructuring'
   - yfinance returns → quarterly return < -40% trigger
   - Constrained LLM classification on triggers to separate operational vs market-wide crash
6. **Backtest engine:**
   - Quarterly snapshots 2010-2024
   - Expanding window, annual retraining
   - AUC, lift, calibration metrics
   - Compare against intercept-only and financial-ratio-only models

---

## Verdict

**Yes, we can build a meaningful free pilot.** It will not be the full four-dimensional model, but it will test the core hypothesis (executive departure + innovation breadth predict distress). If that passes, we have a golden ticket with timelines and clear next-round funding asks.

The quality is high enough that a failure to reject the null would be an honest, publishable result. A successful rejection is a weapon.

Proceed to build the data pipeline.
