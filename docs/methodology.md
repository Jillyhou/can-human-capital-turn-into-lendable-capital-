# Methodology
## Workforce Signals as Predictors of Corporate Credit Distress

**Version:** 0.1.0  
**Date:** 2026-06-11  
**Status:** Working Draft — Pilot Backtest  

---

## 1. Core Hypothesis

> A composite score derived from publicly observable workforce signals predicts future corporate credit distress events with statistically significant accuracy, above and beyond traditional financial ratios.

This hypothesis is **falsifiable**. If the composite score fails to achieve the validation thresholds defined in Section 7, the business case for a workforce-credit bond underwriting engine is rejected.

---

## 2. Target Variable: Credit Distress Event

### 2.1 Definition

A company experiences a **Credit Distress Event** within the next 12 months if **any** of the following occurs:

1. **Formal Default / Missed Payment** — missed debt service, formal default on bonds/notes/loans, or debt restructuring.
2. **Rating Downgrade** — downgrade of two or more notches by Moody's or S&P within any 12-month window.
3. **Operational Failure Crash** — single-quarter stock price decline >40%, with proximate cause identified as operational failure (not market-wide drawdown), verified via earnings call transcripts and contemporaneous news.
4. **Bankruptcy / Restructuring** — Chapter 11 filing, involuntary bankruptcy petition, or disclosed inability to pay debts.

### 2.2 Data Sources

- **Formal events:** S&P Capital IQ, Moody's Default & Recovery Database, CRSP/Compustat, SEC EDGAR filings.
- **Operational failure crashes:** SEC EDGAR 8-K filings (Items 5.02/5.03), earnings call transcripts, news headlines. Classified via regex keyword matching with boilerplate exclusion, then manually spot-checked.
- **Rating events:** SEC EDGAR 8-K filings (Item 5.03), press releases, rating agency disclosures.

### 2.3 Label Construction Procedure

Labels are constructed using **only publicly available filings cached before the observation date** (no look-ahead bias).

For each company-quarter observation:
1. Define the label window as the next 4 quarters (12 months).
2. Scan all 8-K filings dated within the label window.
3. Apply distress regex to 8-K text, excluding safe-harbor boilerplate.
4. Flag `is_distress = 1` if any filing matches; else `0`.

See `src/target/credit_labels.py` for the exact regex and exclusion rules.

### 2.4 Measurement Absence vs. Signal Absence

- **Signal absence:** Company had no distress event in the window → `is_distress = 0`.
- **Measurement absence:** Insufficient data to determine distress (e.g., missing filings, unsearchable periods) → observation is **excluded** from the analysis, not labeled negative.

---

## 3. Universe Selection

### 3.1 Full Backtest Universe

- **Country:** United States
- **Exchanges:** NYSE, NASDAQ, AMEX
- **Minimum market cap:** $500M USD at observation date
- **Minimum employees:** 500
- **Excluded SIC codes:** 49 (Utilities), 60–65 (Financials)
- **Time range:** 2010–2024 quarterly snapshots

### 3.2 Pilot Universe (5-Company)

The initial validation uses a **mid-cap** subset to avoid mega-cap confounding factors (diversified revenue streams, institutional coverage, investor relations infrastructure).

**Pilot criteria:**
- Market cap: $2B–$50B at observation date
- Publicly traded on NYSE or NASDAQ
- Minimum 4 years of public 8-K history
- At least one known executive or board transition during 2014–2024
- No选篮 (financials, utilities) per SIC exclusion

**Rationale:** Mid-cap companies have:
- Higher relative impact of key-person departures
- Less analyst coverage → greater potential for signal alpha
- Sufficient public filing history for label construction
- Manageable data acquisition scope for pilot validation

---

## 4. Predictor Variables: Raw Workforce Signals

Signals are grouped into four categories. All are derived from **publicly observable data** only.

### 4.1 Category A: Attrition & Retention (25% weight)

| Metric | Source | Construction |
|--------|--------|-------------|
| Executive departure flag | SEC EDGAR 8-K Items 5.02/5.03 | `1` if any C-suite/board departure in quarter; else `0` |
| Board churn flag | SEC EDGAR 8-K | `1` if ≥2 board member changes in quarter; else `0` |
| Filing volume | SEC EDGAR | Count of 8-K and 10-Q filings in quarter (proxy for disclosure activity) |

**Rationale:** executive and board departures are the most direct public proxy for organizational instability.

### 4.2 Category B: Skill Density & Trajectory (25% weight)

| Metric | Source | Construction |
|--------|--------|-------------|
| AI/ML keyword density | Public career pages | Fraction of job postings containing AI/ML terms |
| Job postings volume | Public career pages | Heuristic count of active job listings |

**Rationale:** Rising sophistication in hiring signals investment in future capabilities; falling sophistication signals cost-cutting or strategic drift.

### 4.3 Category C: Employee Sentiment & Reputation (25% weight)

| Metric | Source | Construction |
|--------|--------|-------------|
| Overall rating | Glassdoor | Employer overall rating (1–5 scale) |
| CEO approval | Glassdoor | CEO approval percentage |
| Recommend to friend | Glassdoor | Recommend-to-friend percentage |

**Rationale:** Employee sentiment is a leading indicator of voluntary turnover, productivity, and cultural health. Low sentiment precedes attrition.

### 4.4 Category D: Innovation Breadth (25% weight)

| Metric | Source | Construction |
|--------|--------|-------------|
| Patent breadth | USPTO assignments | Count of distinct active inventors on patents assigned to company in rolling 4-quarter window |
| Patent concentration | USPTO assignments | Herfindahl index of inventor contributions (reserved for future weighting optimization) |

**Rationale:** Loss of key inventors signals erosion of innovation capacity. Broad inventor base signals institutionalized R&D.

---

## 5. Composite Talent Score

### 5.1 Normalization

Each raw metric is converted to a **cross-sectional percentile rank** (0–100) within each quarter. This controls for:
- Sector effects (tech vs. industrial hiring patterns differ)
- Size effects (large firms file more 8-Ks regardless of health)
- Macro effects (recessions shift all sentiment downward)

Missing values are imputed with the **quarterly cross-sectional median** to avoid edge-biased zero-filling.

### 5.2 Weighting (Pilot Phase)

Equal-weighted composite:
```
Talent Score = mean(
  Percentile(Executive Departures),
  Percentile(Board Churn),
  Percentile(Filing Volume),
  Percentile(AI Job Density),
  Percentile(Glassdoor Rating),
  Percentile(CEO Approval),
  Percentile(Patent Breadth)
)
```

Range: 0–100, where 100 = best possible workforce health (top percentile on all metrics).

### 5.3 Calibration

The raw Talent Score is mapped to a predicted probability of distress via:
- **Isotonic regression** (preferred) or
- **Logistic calibration**

Calibration is fit on the training set only and applied to validation/test sets.

---

## 6. Financial Control Variables

To test **additivity**, the model includes traditional financial ratios as controls:

| Variable | Proxy | Source |
|----------|-------|--------|
| Leverage | Debt / EBITDA | SEC EDGAR XBRL / Yahoo Finance |
| Interest coverage | EBIT / Interest expense | SEC EDGAR XBRL / Yahoo Finance |
| Altman Z-Score | Bankruptcy prediction score | Computed from SEC filings |

These controls are included in the additive regression but **not** in the raw Talent Score.

---

## 7. Backtest Protocol

### 7.1 Time Split

| Period | Role | Years |
|--------|------|-------|
| Training | Model fitting, weight calibration | 2010–2019 |
| Validation | Hyperparameter tuning, early stopping | 2020–2021 |
| Out-of-Sample Test | Final hypothesis test | 2022–2024 |

### 7.2 Walk-Forward Validation

- Quarterly re-estimation with expanding window
- Forecast horizon: 12 months
- Snapshot quarters: Q1, Q2, Q3, Q4
- Features computed using data **available as of** the snapshot date

### 7.3 Performance Metrics

1. **AUC-ROC** — discrimination ability. Target: >0.78 out-of-sample.
2. **Precision-Recall** — relevant given rare events. Target: precision > base rate in top decile.
3. **Lift (Top Decile)** — distress rate in bottom Talent Score decile divided by universe base rate. Target: ≥3x.
4. **Additivity Test** — logistic regression with Talent Score + financial controls. Target: Talent Score coefficient p < 0.01, and model AUC improves by ≥2 points over financial controls alone.

### 7.4 Success Criteria

The hypothesis is **accepted** only if **all** of:
- AUC-ROC ≥ 0.78 on 2022–2024 test set
- Bottom decile lift ≥ 3x base rate
- Talent Score coefficient statistically significant (p < 0.01) in additive logistic regression
- Signal is robust to weight perturbation (±10% on any category weight)

---

## 8. Additive Hypothesis Test

The critical business claim is not just that the score predicts distress, but that it predicts **above and beyond** what is already known.

**Procedure:**
1. Fit Model A: financial controls only (leverage, interest coverage, Altman Z) → AUC_A
2. Fit Model B: financial controls + Talent Score → AUC_B
3. Test: AUC_B − AUC_A ≥ 0.02 and Talent Score coefficient p < 0.01

If this fails, the workforce signal is redundant and cannot command a premium in bond underwriting.

---

## 9. Data Quality Standards

### 9.1 Required Coverage

- **Executive departure coverage:** ≥90% of company-quarters have at least one 8-K on file (fallback: 10-K/10-Q textual scan if 8-K sparse).
- **Glassdoor coverage:** ≥80% of pilot companies have ≥10 reviews.
- **Patent coverage:** ≥70% of pilot companies have ≥1 USPTO patent in the rolling window.
- **Financial data coverage:** ≥95% of company-quarters have valid ratio values.

### 9.2 Missing Data Handling

- **MCAR / MAR:** Imputed with cross-sectional quarterly median.
- **MNAR:** Flagged in a `missing_flag` column; sensitivity analysis reported.
- **Systematic absence** (e.g., company never had patents): coded as `0` with a `patent_ever_filed` flag.

### 9.3 Noise Mitigation

- No generic single-word distress keywords (e.g., "risk" alone is ignored).
- No forward-looking boilerplate (safe-harbor disclaimers excluded).
- Quarterly aggregation, not daily, to reduce spurious volatility.
- Cross-sectional percentile rank to remove sector/size confounders.

---

## 10. Limitations

1. **Public signal ceiling:** Public workforce data is noisier than private HR records. The backtest establishes the lower bound of signal strength; private data will only improve it.
2. **Survivorship bias:** Only currently listed companies are included. Delisted firms (failed, acquired) are excluded unless captured via SEC EDGAR historical filings.
3. **Sparse events:** Corporate defaults remain rare (~1–2% annual base rate). Precision-recall is more informative than AUC.
4. **Causality:** The model predicts correlation, not causation. Workforce deterioration may be a symptom, not a cause, of distress.
5. **Temporal drift:** The relationship between workforce signals and credit outcomes may shift across decades (2010s vs. 2020s).

---

## 11. Reproducibility

All artifacts required to reproduce this backtest are committed to version control:

- `config/universe.yaml` — universe and time split parameters
- `src/target/credit_labels.py` — label construction code
- `src/features/*` — feature engineering modules
- `src/model/talent_score.py` — score construction and logistic model
- `scripts/run_walk_forward.py` — backtest runner
- `data/raw/8k/` — cached 8-K HTML filings (SEC EDGAR)
- `data/raw/submissions/` — cached SEC submission JSON metadata
- `data/interim/` — intermediate parquet artifacts

Open-source release excludes proprietary data sources (e.g., Revelio Labs, paid Glassdoor API). Methodology and model weights are fully disclosed.

---

## 12. Pilot → Production Scaling

Upon pilot validation:
- Expand to full S&P 500 or Russell 1000
- Replace naive Glassdoor scraping with API access or purchased sentiment feed
- Add LinkedIn attrition signals (aggregated, anonymized)
- Introduce time-varying weights via logistic regression or random forest trained on pilot results
- Implement quarterly automated refresh and live dashboard

---

*This document is the source of truth for the backtest. Any deviation from these rules must be documented as an exception with stated rationale.*
