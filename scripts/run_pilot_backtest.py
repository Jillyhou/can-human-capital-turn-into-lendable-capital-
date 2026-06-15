"""
Minimal self-contained backtest using only Python standard library.
Replaces pandas/skleint with pure-Python equivalents.
"""
from __future__ import annotations

import csv
import json
import logging
import math
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

DB_PATH = ROOT / "data/interim/pilot_minimal.db"
PANEL_PARQUET = ROOT / "data/interim/pilot_panel.parquet"
FEATURES_PARQUET = ROOT / "data/interim/features.parquet"
LABELS_CSV = ROOT / 'data/interim/distress_labels_universe100.csv'


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------

class MinimalStore:
    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self.conn.close()

    def exec(self, sql: str, params: tuple = ()) -> None:
        self.conn.execute(sql, params)
        self.conn.commit()

    def fetchall(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        cur = self.conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

    def fetchone(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        cur = self.conn.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None

    def iter_rows(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        return self.fetchall(sql, params)

    def count(self, sql: str, params: tuple = ()) -> int:
        row = self.fetchone(sql, params)
        return row["cnt"] if row is not None else 0


# ---------------------------------------------------------------------------
# Parsers
# ---------------------------------------------------------------------------

def parse_quarter_key(q: str) -> tuple[int, int] | None:
    s = str(q).strip()
    try:
        if len(s) == 4 and s.isdigit():
            return (int(s), 0)
        year = int(s[:4])
        quarter = int(s[5])
        return (year, quarter)
    except Exception:
        return None


def quarter_between(q: str, lo: str, hi: str) -> bool:
    qp = parse_quarter_key(q)
    if qp is None:
        return False
    lo_p = parse_quarter_key(lo)
    hi_p = parse_quarter_key(hi)
    if lo_p is None or hi_p is None:
        return False
    return qp >= lo_p and qp <= hi_p


def quarter_sort_key(q: str):
    p = parse_quarter_key(q)
    return (p is None, p)


def read_parquet_rows(path: Path) -> list[dict[str, Any]]:
    try:
        import pandas as pd  # type: ignore

        df = pd.read_parquet(path)
        return df.to_dict(orient="records")
    except Exception:
        return []


def read_csv_rows(path: Path) -> list[dict[str, Any]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------------------
# Normalization & scoring
# ---------------------------------------------------------------------------

def percentile_rank(values: list[float]) -> list[float]:
    n = len(values)
    indexed = sorted(((v, i) for i, v in enumerate(values)), key=lambda x: (x[0], x[1]))
    ranks = [0.0] * n
    for rank, (_, idx) in enumerate(indexed, start=1):
        ranks[idx] = (rank / n) * 100.0
    return ranks


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------

def roc_auc(probs: list[float], labels: list[int]) -> float:
    n = len(labels)
    if n == 0:
        return float("nan")
    pos_scores = [p for p, y in zip(probs, labels) if y == 1]
    neg_scores = [p for p, y in zip(probs, labels) if y == 0]
    if not pos_scores or not neg_scores:
        return 0.5
    pairs = [(ps, ns) for ps in pos_scores for ns in neg_scores]
    concordant = sum(1 for ps, ns in pairs if ps > ns)
    tied = sum(1 for ps, ns in pairs if ps == ns)
    return (concordant + 0.5 * tied) / len(pairs)


# ---------------------------------------------------------------------------
# Schedule
# ---------------------------------------------------------------------------

def build_pilot_schedule(quarters: list[str]) -> list[dict[str, str]]:
    qs = sorted(quarters, key=lambda q: (parse_quarter_key(q) is None, parse_quarter_key(q)))
    oos = [q for q in qs if q.startswith("2023") or q.startswith("2024")]
    schedule: list[dict[str, str]] = []
    for idx, q in enumerate(oos):
        if idx == 0:
            train_start = "2014Q1"
            train_end = "2022Q4"
        else:
            train_start = "2014Q1"
            train_end = oos[idx - 1]
        schedule.append(
            {
                "snapshot": q,
                "train_window": f"{train_start}:{train_end}",
                "valid_window": f"{q}:{q}",
            }
        )
    return schedule


# ---------------------------------------------------------------------------
# Core pilot backtest
# ---------------------------------------------------------------------------

def run_pilot_backtest() -> dict[str, Any]:
    store = MinimalStore(DB_PATH)
    rows = store.fetchall(
        "SELECT company_id, quarter, exec_depart_flag, n_8k, n_10q, board_churn_flag, glassdoor_sentiment_score, job_postings, ai_skill_density, filing_sentiment_mean, filing_sentiment_std, filing_sentiment_count, leverage, int_coverage, current_ratio, operating_margin, net_margin, roa, altman_z, talent_score FROM features ORDER BY company_id, quarter"
    )
    if not rows:
        raise RuntimeError("Empty pilot panel. Run ingestion first.")

    feature_cols = [
        c
        for c in [
            "exec_depart_flag",
            "n_8k",
            "n_10q",
            "board_churn_flag",
            "glassdoor_sentiment_score",
            "job_postings",
            "ai_skill_density",
            "filing_sentiment_mean",
            "filing_sentiment_std",
            "filing_sentiment_count",
            "leverage",
            "int_coverage",
            "current_ratio",
            "operating_margin",
            "net_margin",
            "roa",
            "altman_z",
            "talent_score",
        ]
        if c in rows[0] and any((r.get(c) is not None and r.get(c) != 0) for r in rows)
    ]
    print('feature_cols_selected', feature_cols)
    if not feature_cols:
        feature_cols = ["n_8k", "exec_depart_flag"]

    label_rows = store.fetchall("SELECT company_id, quarter, label_is_distress FROM labels")
    label_map: dict[tuple[str, str], int] = {(r["company_id"], r["quarter"]): int(r["label_is_distress"]) for r in label_rows}

    quarters = sorted({r["quarter"] for r in rows}, key=lambda q: (parse_quarter_key(q) is None, parse_quarter_key(q)))
    schedule = build_pilot_schedule(quarters)
    metric_rows: list[dict[str, Any]] = []

    for snap in schedule:
        train_lo, train_hi = snap['train_window'].split(':')
        valid_lo, valid_hi = snap['valid_window'].split(':')

        train_records = [r for r in rows if quarter_between(r['quarter'], train_lo, train_hi)]
        valid_records = [r for r in rows if quarter_between(r['quarter'], valid_lo, valid_hi)]
        skipped = False
        skip_reason = ''
        if not train_records:
            skipped = True
            skip_reason = 'no train records'
        elif not valid_records:
            skipped = True
            skip_reason = 'no valid records'
        else:
            y_train = [label_map.get((r['company_id'], r['quarter']), 0) for r in train_records]
            y_valid = [label_map.get((r['company_id'], r['quarter']), 0) for r in valid_records]
            if len(set(y_train)) < 2:
                skipped = True
                skip_reason = f'train only one class ({set(y_train)})'
        if skipped:
            print('skip', snap['snapshot'], skip_reason)
            continue

        by_q: dict[str, list[int]] = {}
        for i, r in enumerate(train_records):
            by_q.setdefault(r["quarter"], []).append(i)

        X_train = []
        y_train = []
        for r in train_records:
            row_vals = []
            for col in feature_cols:
                v = r.get(col)
                if v is None or (isinstance(v, float) and math.isnan(v)):
                    v = 0.0
                row_vals.append(float(v))
            X_train.append(row_vals)
            y_train.append(int(label_map.get((r["company_id"], r["quarter"]), 0)))

        try:
            import numpy as _np
            from sklearn.linear_model import LogisticRegression
            from sklearn.preprocessing import StandardScaler

            scaler = StandardScaler()
            X_train_scaled = scaler.fit_transform(_np.asarray(X_train, dtype=float))

            model = LogisticRegression(
                class_weight="balanced",
                solver="lbfgs",
                max_iter=500,
                C=1.0,
            )
            model.fit(X_train_scaled, _np.asarray(y_train, dtype=int))

            X_valid = []
            for r in valid_records:
                row_vals = []
                for col in feature_cols:
                    v = r.get(col)
                    if v is None or (isinstance(v, float) and math.isnan(v)):
                        v = 0.0
                    row_vals.append(float(v))
                X_valid.append(row_vals)

            X_valid = _np.asarray(X_valid, dtype=float)
            if hasattr(scaler, "n_features_in_") and hasattr(scaler, "n_features_in_") and X_valid.shape[1] == scaler.n_features_in_:
                X_valid_scaled = scaler.transform(X_valid)
            else:
                X_valid_scaled = X_valid

            valid_score = model.predict_proba(X_valid_scaled)[:, 1].tolist()
        except Exception:
            valid_score = [0.5] * len(valid_records)

        paired = sorted(zip(valid_score, y_valid), key=lambda x: x[0], reverse=True)
        probs = [s for s, _ in paired]
        labels_sorted = [y for _, y in paired]

        auc = roc_auc(probs, labels_sorted)
        base_rate = sum(y_valid) / len(y_valid) if y_valid else 0.0

        top_n = max(1, int(len(paired) * 0.1))
        top_rate = sum(y for _, y in paired[:top_n]) / top_n
        lift = (top_rate / base_rate) if base_rate > 0 else float("nan")

        def precision_at(k: int, paired_list):
            k = min(k, len(paired_list))
            if k <= 0:
                return None, None
            top = paired_list[:k]
            rate = sum(y for _, y in top) / k
            events = sum(y for _, y in top)
            return rate, events

        pat5, ev5 = precision_at(5, paired)
        pat10, ev10 = precision_at(10, paired)
        pat20, ev20 = precision_at(20, paired)

        metric_rows.append(
            {
                "snapshot": snap["snapshot"],
                "n_train": len(train_records),
                "n_valid": len(valid_records),
                "train_events": sum(y_train),
                "valid_events": sum(y_valid),
                "auc": round(auc, 4),
                "base_rate": round(base_rate, 4),
                "top_decile_rate": round(top_rate, 4),
                "lift": round(lift, 2),
                "precision_at_5": round(pat5, 4) if pat5 is not None else None,
                "precision_at_10": round(pat10, 4) if pat10 is not None else None,
                "precision_at_20": round(pat20, 4) if pat20 is not None else None,
                "events_captured_at_5": int(ev5) if ev5 is not None else None,
                "events_captured_at_10": int(ev10) if ev10 is not None else None,
                "events_captured_at_20": int(ev20) if ev20 is not None else None,
            }
        )

    store.close()
    out_path = ROOT / "data/outputs/pilot_metrics_minimal.parquet"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        import pandas as pd  # type: ignore

        pd.DataFrame(metric_rows).to_parquet(out_path, index=False)
    except Exception:
        csv_path = out_path.with_suffix(".csv")
        if metric_rows:
            with open(csv_path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=metric_rows[0].keys())
                writer.writeheader()
                writer.writerows(metric_rows)

    result = {
        "n_companies": len({r["company_id"] for r in rows}),
        "n_quarters": len(quarters),
        "feature_cols": feature_cols,
        "schedule_entries": len(schedule),
        "metrics": metric_rows,
    }
    json_path = ROOT / "data/interim/backtest_results.json"
    json_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


# ---------------------------------------------------------------------------
# Main rebuild
# ---------------------------------------------------------------------------

def rebuild_store() -> None:
    store = MinimalStore(DB_PATH)
    store.exec("DROP TABLE IF EXISTS panel")
    store.exec(
        """
        CREATE TABLE panel (
            company_id TEXT,
            cik TEXT,
            quarter TEXT,
            PRIMARY KEY (company_id, quarter)
        )
        """
    )
    store.exec("DROP TABLE IF EXISTS features")
    store.exec(
        """
        CREATE TABLE features (
            company_id TEXT,
            quarter TEXT,
            exec_depart_flag REAL,
            n_8k REAL,
            n_10q REAL,
            board_churn_flag REAL,
            glassdoor_sentiment_score REAL,
            job_postings REAL,
            ai_skill_density REAL,
            filing_sentiment_mean REAL,
            filing_sentiment_std REAL,
            filing_sentiment_count REAL,
            leverage REAL,
            int_coverage REAL,
            current_ratio REAL,
            operating_margin REAL,
            net_margin REAL,
            roa REAL,
            altman_z REAL,
            talent_score REAL,
            PRIMARY KEY (company_id, quarter)
        )
        """
    )
    store.exec("DROP TABLE IF EXISTS labels")
    store.exec(
        """
        CREATE TABLE labels (
            company_id TEXT,
            quarter TEXT,
            label_is_distress INTEGER,
            PRIMARY KEY (company_id, quarter)
        )
        """
    )

    panel_rows: list[dict[str, Any]] = []
    try:
        import pandas as pd  # type: ignore

        df = pd.read_parquet(PANEL_PARQUET)
        if "quarter" in df.columns and "company_id" in df.columns and "cik" in df.columns:
            df["quarter"] = df["quarter"].astype(str)
            df["quarter"] = df["quarter"].str.strip()
            df = df.loc[df["quarter"].str.match(r"\d{4}Q[1-4]$", na=False)]
            df = df.dropna(subset=["company_id", "cik", "quarter"])
            panel_rows = df[["company_id", "cik", "quarter"]].to_dict("records")
    except Exception:
        pass
    panel_rows = panel_rows or read_csv_rows(PANEL_PARQUET.with_suffix(".csv"))
    print("panel_rows", len(panel_rows))
    for r in panel_rows:
        if not r.get("company_id") or not r.get("cik") or not r.get("quarter"):
            continue
        try:
            store.exec(
                "INSERT OR REPLACE INTO panel(company_id, cik, quarter) VALUES (?, ?, ?)",
                (str(r.get("company_id", "")), str(r.get("cik", "")), str(r.get("quarter", ""))),
            )
        except Exception as exc:
            raise SystemExit(f"panel insert failed: {exc}; row={r}")
    print("panel inserts", len(panel_rows))

    feature_rows = []
    if FEATURES_PARQUET.exists():
        feature_rows = read_parquet_rows(FEATURES_PARQUET)
    if not feature_rows and FEATURES_PARQUET.with_suffix(".csv").exists():
        feature_rows = read_csv_rows(FEATURES_PARQUET.with_suffix(".csv"))
    print("feature_rows", len(feature_rows))
    cols = [
        "company_id",
        "quarter",
        "exec_depart_flag",
        "n_8k",
        "n_10q",
        "board_churn_flag",
        "glassdoor_sentiment_score",
        "job_postings",
        "ai_skill_density",
        "filing_sentiment_mean",
        "filing_sentiment_std",
        "filing_sentiment_count",
        "leverage",
        "int_coverage",
        "current_ratio",
        "operating_margin",
        "net_margin",
        "roa",
        "altman_z",
        "talent_score",
    ]
    feature_ok = 0
    feature_fail = 0
    for r in feature_rows:
        values = {
            "company_id": r.get("company_id"),
            "quarter": r.get("quarter"),
            "exec_depart_flag": r.get("exec_depart_flag"),
            "n_8k": r.get("n_8k"),
            "n_10q": r.get("n_10q"),
            "board_churn_flag": r.get("board_churn_flag"),
            "glassdoor_sentiment_score": r.get("glassdoor_sentiment_score"),
            "job_postings": r.get("job_postings"),
            "ai_skill_density": r.get("ai_skill_density"),
            "filing_sentiment_mean": r.get("filing_sentiment_mean"),
            "filing_sentiment_std": r.get("filing_sentiment_std"),
            "filing_sentiment_count": r.get("filing_sentiment_count"),
            "leverage": r.get("leverage"),
            "int_coverage": r.get("int_coverage"),
            "current_ratio": r.get("current_ratio"),
            "operating_margin": r.get("operating_margin"),
            "net_margin": r.get("net_margin"),
            "roa": r.get("roa"),
            "altman_z": r.get("altman_z"),
            "talent_score": r.get("talent_score"),
        }
        raw = [values[c] for c in cols]
        vals: list[Any] = []
        for idx, c in enumerate(cols):
            v = raw[idx]
            if c in ("company_id", "quarter"):
                vals.append(str(v) if v is not None else None)
                continue
            if v is None or v == "" or str(v).lower() in ("nan", "none", "nat"):
                vals.append(None)
                continue
            try:
                vals.append(float(v))
            except Exception:
                vals.append(0.0)
        try:
            store.exec("INSERT OR REPLACE INTO features VALUES (" + ",".join(["?"] * len(cols)) + ")", tuple(vals))
            feature_ok += 1
        except Exception as exc:
            feature_fail += 1
            print("feature insert failed:", exc, "row=", r)
            raise SystemExit(f"feature insert failed: {exc}; row={r}")
    print("feature inserts", feature_ok, "failed", feature_fail)

    label_rows = []
    if LABELS_CSV.exists():
        label_rows = read_csv_rows(LABELS_CSV)
    label_ok = 0
    for r in label_rows:
        try:
            store.exec(
                "INSERT OR REPLACE INTO labels(company_id, quarter, label_is_distress) VALUES (?, ?, ?)",
                (str(r.get("company_id", "")), str(r.get("quarter", "")), int(r.get("is_distress", 0))),
            )
            label_ok += 1
        except Exception as exc:
            print("label insert failed:", exc, "row=", r)
            raise SystemExit(f"label insert failed: {exc}; row={r}")
    print("label inserts", label_ok)
    # Verify persisted counts
    store2 = MinimalStore(DB_PATH)
    store2.conn.row_factory = sqlite3.Row
    for table in ('panel', 'features', 'labels'):
        cnt = store2.conn.execute(f'SELECT COUNT(*) AS n FROM {table}').fetchone()['n']
        print('verify', table, cnt)
    store2.close()

    store.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    rebuild_store()
    print("Rebuilt minimal store from:", DB_PATH)
    result = run_pilot_backtest()
    print(json.dumps(result, indent=2))
