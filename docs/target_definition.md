# Credit Distress Event: Target Variable Definition

## Event Types (Positive Label)
| Event Type | Threshold / Criteria | Primary Sources | Priority |
|---|---|---|---|
| **DEFAULT_MISSED_PAYMENT** | Missed interest or principal on public debt, or formal default | S&P Capital IQ Default/Recovery Database, Moody's Default & Recovery Database | 1 — clearest label |
| **RATING_DOWNGRADE** | 2+ notch downgrade by Moody's OR S&P within any rolling 12-month window | S&P Capital IQ, Moody's News/Release | 2 — requires corroboration to rule out pure sector re-rating |
| **BANKRUPTCY_RESTRUCTURE** | Chapter 11 filing, out-of-court debt restructure, or distressed exchange | SEC EDGAR filings (SC 13D/E, 8-K), news wire | 1 — clearest label |
| **EQUITY_OPER_CRASH** | Stock price decline > 40% in a single quarter. Must be operational, NOT market-wide. | Ravenpack / Namely.io for operational driver tagging | 3 — most subjective; use constrained LLM first, human review of all positives |

## Negative Label (Control / Non-Event)
No credit event observed in the subsequent 12 months, AND the company is not delisted by month 12.

## Observation Window Design
- **Quarterly snapshots:** Mar 31, Jun 30, Sep 30, Dec 31
- **Label date:** Snapshot date (t)
- **Label window:** t + 1 month through t + 12 months
- **Label assignment date:** t + 13 months (when the window fully closes and label is locked)

## Censoring / Truncation Rules
| Scenario | Treatment |
|---|---|
| Company acquired mid-label window | Treat as neg (exclude from event pool, no credit event attributed to acquirer) |
| Company spins off the distressed subsidiary | Exclude observation; label is NA for that snapshot |
| Delisted before t+12 without bankruptcy | Exclude (unclear outcome) |
| Company collapses in market-wide crash (equity) | Equity event excluded from count; check remaining signal categories |

## Label Leakage Guards
- No 8-K item 5.03 (executive departure) filed within the label window can be used in the score calculation — these must lag the label by at least 1 full quarter
- Any sentiment score from Glassdoor/Blind/Comparably is computed using t-1 data only (t is snapshot date)
- Patents/Publications used must have filing/publication date < t

## Target Variable Schema (Draft)
```
credit_distress_label
  company_id: string
  snapshot_date: date           # Quarterly observation date (t)
  label_window_start: date      # t + 1 month
  label_window_end: date        # t + 12 months
  event_types: list[string]     # from the set above
  event_date: date | null       # earliest event date in window, if any
  is_distress: int              # 0 / 1
  censored: bool                # true if excluded by rules above
  label_created_at: date        # t + 13 months (when label was created/locked)
  review_status: string         # confirmed / pending / rejected
  reviewer: string | null
```

## Universe Filters for Label Construction
- U.S. public companies listed on NYSE/NASDAQ/AMEX
- Market cap > $500M at snapshot date (nominal, not inflation-adjusted)
- > 500 employees at snapshot date (CRSP/Compustat or Bloomberg field EMP)
- Minimum of 5 quarters of preceding workforce signal history (signal starts t-6 at minimum)

## Expected Base Rate
Using S&P/Capital IQ historical rates 2010-2024 for the filtered universe, we expect:
- Annual default rate: ~0.4-0.6%
- Annual significant downgrade (>=2 notch) rate: ~3-5%
- Combined distress event rate: ~3.5-6.5% annually
This positive class rate is sufficient for logistic regression with dimension ~30-50 features, provided we use class weighting or SMOTE.

## Questions to Resolve Before Locking
1. Do we include HY-rated companies in universe? (Weaker labels = more noise; stronger signal = more positives.)
2. Should we exclude regulated utilities/financials? (Different distress mechanics, different workforce signal schema.)
3. For EQUITY_OPER_CRASH, do we:
   a) Tag all events with LLM then sample 100% for human review? Yes.
   b) Exclude if coincident with S&P 500 >15% intra-quarter decline? Yes + human confirms.
4. Cross-period consistency: how do we handle S&P/Moody's notation changes (e.g., Moody's moving from A3 to Baa2 = 1 notch?) We use Moody's/S&P published rating grid tables and numeral code them precisely.
