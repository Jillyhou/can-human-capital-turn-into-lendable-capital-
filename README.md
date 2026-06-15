# Talent Credit Score
## Predicting Credit Distress via Workforce Signals

**Objective:** Backtest whether publicly observable workforce signals predict corporate credit distress events with statistically significant accuracy, above and beyond traditional financial ratios.

**Status:** Phase 1 — Data Acquisition & Architecture Design

## Project Structure
```
TalentCreditScore/
├── README.md
├── requirements.txt
├── config/
│   └── universe.yaml          # Company universe, time windows, thresholds
├── src/
│   ├── features/              # Feature engineering pipeline
│   ├── target/                # Target variable (credit distress) construction
│   ├── model/                 # Composite score, calibration, ML models
│   └── pipeline/              # End-to-end orchestration
├── data/
│   ├── external/              # Static reference data (GICS, exchanges)
│   ├── raw/                   # Raw imports from data vendors
│   ├── interim/               # Cleaned, transformed intermediate data
│   └── processed/             # Final feature matrices and labels
├── notebooks/
│   ├── 01_data_exploration/
│   ├── 02_feature_engineering/
│   ├── 03_modeling/
│   ├── 04_backtest/
│   └── 05_dashboard/
├── scripts/
│   ├── ingest/                # Data vendor imports
│   ├── transform/             # Cleaning, normalization
│   ├── backtest/              # Walk-forward backtest engine
│   └── evaluation/            # Metrics, statistical tests
└── docs/
    ├── methodology.md
    ├── data_dictionary.md
    ├── target_definition.md
    └── api_reference.md

```

## The Hypothesis
A composite Talent Score derived from four publicly observable workforce signal categories (Attrition & Retention, Skill Density & Trajectory, Employee Sentiment, and Key-Person Dependency) predicts corporate credit distress events (default, severe downgrade, bankruptcy, or operational failure-driven equity crash) within 12 months with:
- AUC > 0.78 out-of-sample (validated 2022–2024)
- 3x distress rate lift in bottom Talent Score decile
- Statistically significant additive predictive power over traditional financial ratios (p < 0.01)

## Four Workstreams (Phase 1)
1. **[WS1]** Target Variable Architecture — Define, source, and construct the labeled dataset
2. **[WS2]** Feature Engineering Framework — Normalization, imputation, look-ahead bias prevention
3. **[WS3]** Backtest Engine Design — Walk-forward validation, time-split logic, metrics
4. **[WS4]** Data Vendor Landscape — Map available public/proprietary sources per signal category, cost, latency

## Data Split
- Train: 2010–2019
- Validation: 2020–2021
- OOS Test: 2022–2024
