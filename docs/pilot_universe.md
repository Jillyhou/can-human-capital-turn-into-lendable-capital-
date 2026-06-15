# 5-Company Pilot Universe — Mid-Cap Selection

**Date:** 2026-06-11  
**Purpose:** Validate the credit distress signal before expanding to a broader index  
**Selection criteria:**
- Publicly traded on NYSE or NASDAQ
- Market cap $2B–$70B at selection date
- Minimum 500 employees
- Sufficient public filing history (2014–2024)
- Diverse sectors to avoid sector-only confounding
- At least one documented executive transition in the 8-K cache or during the backtest window
- Excluded: pure financials and utilities per SIC filter in `config/universe.yaml`

---

## Selected Companies

| Rank | Ticker | Name | CIK | Exchange | Sector (GICS) | Reason for Inclusion |
|------|--------|------|-----|----------|---------------|----------------------|
| 1 | BBIO | BridgeBio Pharma, Inc. | 1805771 | NASDAQ | Health Care (Biotech) | R&D-driven, key-person risk from scientific founders; biotech volatility aligns with patent/inventor signal strength |
| 2 | DV | DoubleVerify Holdings, Inc. | 1792849 | NYSE | Communication Services (Digital Advertising) | Pure-play ad-tech; clear skill-density trajectory; reasonable Glassdoor coverage expected |
| 3 | CRISPR | CRISPR Therapeutics AG | 1773381 | NASDAQ | Health Care (Biotech) | Gene-edit platform; visibility of key-scientist departures via patent authorship and press; distressed-event history exists in biospace |
| 4 | STNE | StoneCo Ltd. | 1761915 | NASDAQ | Financial Technology | LatAm fintech exposure; macro-sensitive; employment sentiment and CFO transitions are informative for credit |
| 5 | LYFT | Lyft, Inc. | 0001712463 | NASDAQ | Consumer Discretionary (Ride-Hailing) | High Glassdoor volume; significant executive turnover since IPO; clear employee-sentiment signal |

---

## Rationale for Avoiding Mega-Caps

Apple, Microsoft, NVIDIA, Amazon, and Alphabet fail the pilot criteria for specific backtest reasons:
- **Base rate suppression:** Mega-caps have near-zero annualized distress probability, making precision-recall uninformative at small scale.
- **Signal ceiling public-data ceiling:** Public filing data for these firms is too clean; workforce disruption is smoothed by institutional scale.
- **Pilot noise floor:** We need enough distress variation to falsify or verify the hypothesis. Mid-caps provide more events per observation.

---

## CIK Mapping (Confirmed)

These CIKs will be used for SEC EDGAR 8-K caching and submission JSON lookups:
- BBIO — CIK 1805771
- DV — CIK 1792849
- CRISPR — CIK 1773381
- STNE — CIK 1761915
- LYFT — CIK 1712463

---

## Data File Locations

- Pilot roster: `data/raw/submissions/pilot_universe.parquet` or `.csv` (to be created)
- 8-K cache: `data/raw/8k/` using filename pattern `{CIK}__{accession}.html`
- Feature matrix: `data/interim/features.parquet`
- Labels: `data/interim/distress_labels.csv`

---

## Backtest Scope for Pilot

- Quarter range: 2014Q1 – 2024Q4
- Snapshot cadence: quarterly
- Label window: 12 months forward
- Minimum events required: 1 distress event across pilot panel (config threshold is 30 for full backtest; pilot is exploratory)

---

*This page is the canonical source for the 5-company roster. Any change must update this file and rerun `scripts/build_panel.py`.*
