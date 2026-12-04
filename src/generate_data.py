"""Generate the SYNTHETIC source data for this project.

The company ("SwiftServe Fulfilment") is fictional. All records are generated
with a fixed random seed, so every run produces the same files.

Three source files are produced, mimicking what an MIS analyst typically receives:
  1. ops_orders_export.csv   - order export from the operations system
  2. finance_billing.csv     - invoice export from the finance/billing system
  3. monthly_targets.csv     - monthly targets per branch set by management

Data-quality problems are injected ON PURPOSE (and counted in
data/raw/injected_issues.json) so that the cleaning, validation and
reconciliation steps have real work to do.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from config import BRANCHES
from config import PERIOD_END as END
from config import PERIOD_START as START

SEED = 42
BRANCH_WEIGHT = [0.30, 0.28, 0.16, 0.14, 0.12]
CHANNELS = ["Website", "Mobile App", "Marketplace", "Phone"]
CATEGORIES = ["Electronics", "Home", "Fashion", "Grocery", "Books"]
CATEGORY_VALUE = {  # (mean, sd) order value in INR
    "Electronics": (6500, 2500),
    "Home": (2400, 900),
    "Fashion": (1600, 600),
    "Grocery": (900, 300),
    "Books": (550, 200),
}
PROMISED_TAT_HRS = {"Pune": 48, "Mumbai": 48, "Nashik": 72, "Nagpur": 72, "Aurangabad": 72}
# Branch performance profile: (mean actual TAT as share of promise, cancel rate, return rate)
BRANCH_PROFILE = {
    "Pune": (0.70, 0.030, 0.045),
    "Mumbai": (0.86, 0.040, 0.055),
    "Nashik": (0.66, 0.025, 0.040),
    "Nagpur": (0.88, 0.050, 0.060),
    "Aurangabad": (0.74, 0.035, 0.050),
}

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


def build_clean_orders(rng: np.random.Generator) -> pd.DataFrame:
    days = pd.date_range(START, END, freq="D")
    rows = []
    order_no = 100000
    for day in days:
        base = 130 if day.dayofweek < 5 else 95  # weekday vs weekend volume
        if day.month == 9:
            base = int(base * 1.12)  # festive-season build-up in September
        n = rng.poisson(base)
        for _ in range(n):
            order_no += 1
            branch = rng.choice(BRANCHES, p=BRANCH_WEIGHT)
            category = rng.choice(CATEGORIES, p=[0.22, 0.20, 0.25, 0.23, 0.10])
            mean, sd = CATEGORY_VALUE[category]
            value = round(max(99.0, rng.normal(mean, sd)), 2)
            created = day + pd.Timedelta(minutes=int(rng.integers(8 * 60, 21 * 60)))
            tat_share, cancel_p, return_p = BRANCH_PROFILE[branch]
            promised = PROMISED_TAT_HRS[branch]
            r = rng.random()
            dispatched = delivered = pd.NaT
            if r < cancel_p:
                status = "Cancelled"
            else:
                dispatch_hrs = float(rng.uniform(2, 14))
                dispatched = created + pd.Timedelta(hours=dispatch_hrs)
                # September festive load slows every branch by ~8%
                load = 1.08 if day.month == 9 else 1.0
                actual_tat = rng.normal(promised * tat_share * load, promised * 0.18)
                actual_tat = max(dispatch_hrs + 4.0, actual_tat)  # delivery always after dispatch
                delivered = created + pd.Timedelta(hours=actual_tat)
                if delivered > END + pd.Timedelta(days=1):
                    status, delivered = "In Transit", pd.NaT
                elif rng.random() < return_p:
                    status = "Returned"
                else:
                    status = "Delivered"
            rows.append(
                {
                    "order_id": f"SS{order_no}",
                    "order_created_at": created,
                    "branch": branch,
                    "channel": rng.choice(CHANNELS, p=[0.35, 0.40, 0.18, 0.07]),
                    "category": category,
                    "order_value_inr": value,
                    "status": status,
                    "dispatched_at": dispatched,
                    "delivered_at": delivered,
                    "promised_tat_hrs": promised,
                }
            )
    return pd.DataFrame(rows)


def inject_ops_issues(df: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, dict]:
    df = df.copy()
    issues: dict[str, int] = {}
    n = len(df)

    # 1. Inconsistent branch spellings (typed by hand in the source system)
    variants = {"Pune": ["pune", "PUNE ", " Pune"], "Mumbai": ["Bombay", "mumbai"],
                "Nashik": ["Nasik"], "Nagpur": ["nagpur "], "Aurangabad": ["Chhatrapati Sambhajinagar"]}
    idx = rng.choice(n, size=int(n * 0.04), replace=False)
    for i in idx:
        df.at[i, "branch"] = rng.choice(variants[df.at[i, "branch"]])
    issues["branch_spelling_variants"] = len(idx)

    # 2. Missing branch
    idx = rng.choice(n, size=25, replace=False)
    df.loc[idx, "branch"] = np.nan
    issues["missing_branch"] = 25

    # 3. Zero / negative order values
    idx = rng.choice(n, size=18, replace=False)
    df.loc[idx, "order_value_inr"] = rng.choice([0.0, -1.0], size=18) * df.loc[idx, "order_value_inr"]
    issues["zero_or_negative_value"] = 18

    # 4. Delivered before dispatched (system clock / manual entry error)
    delivered_idx = df.index[df["status"] == "Delivered"]
    idx = rng.choice(delivered_idx, size=15, replace=False)
    df.loc[idx, "delivered_at"] = df.loc[idx, "dispatched_at"] - pd.Timedelta(hours=3)
    issues["delivered_before_dispatched"] = 15

    # 5. Status 'Delivered' but no delivery timestamp
    idx = rng.choice(df.index[df["status"] == "Delivered"].difference(idx), size=12, replace=False)
    df.loc[idx, "delivered_at"] = pd.NaT
    issues["delivered_without_timestamp"] = 12

    # 6. Status in mixed case
    idx = rng.choice(n, size=int(n * 0.02), replace=False)
    df.loc[idx, "status"] = df.loc[idx, "status"].str.upper()
    issues["status_mixed_case"] = len(idx)

    # Dates exported as text in DD-MM-YYYY HH:MM (common in Indian exports)
    for col in ["order_created_at", "dispatched_at", "delivered_at"]:
        df[col] = df[col].dt.strftime("%d-%m-%Y %H:%M")

    # 7. Exact duplicate rows (export ran twice for some batches)
    dup = df.sample(n=60, random_state=SEED)
    df = pd.concat([df, dup], ignore_index=True)
    issues["exact_duplicate_rows"] = 60

    df = df.sample(frac=1, random_state=SEED).reset_index(drop=True)
    return df, issues


def build_billing(clean: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, dict]:
    billable = clean[clean["status"].isin(["Delivered", "Returned", "In Transit"])].copy()
    bill = pd.DataFrame(
        {
            "invoice_no": [f"INV{700000 + i}" for i in range(len(billable))],
            "order_id": billable["order_id"].values,
            "invoice_date": billable["order_created_at"].dt.strftime("%Y-%m-%d").values,
            "invoice_amount_inr": billable["order_value_inr"].values,
        }
    )
    issues = {}
    # a) Orders never invoiced
    drop = rng.choice(len(bill), size=40, replace=False)
    bill = bill.drop(bill.index[drop]).reset_index(drop=True)
    issues["orders_missing_in_billing"] = 40
    # b) Amount mismatches (discount applied in billing only / keying errors)
    idx = rng.choice(len(bill), size=55, replace=False)
    bill.loc[idx, "invoice_amount_inr"] = (bill.loc[idx, "invoice_amount_inr"] * rng.uniform(0.85, 0.97, 55)).round(2)
    issues["billing_amount_mismatch"] = 55
    # c) Invoices with no matching order (test / manual invoices)
    extra = pd.DataFrame(
        {
            "invoice_no": [f"INV9{i:05d}" for i in range(20)],
            "order_id": [f"SS9{i:05d}" for i in range(20)],
            "invoice_date": pd.to_datetime(rng.choice(pd.date_range(START, END), 20)).strftime("%Y-%m-%d"),
            "invoice_amount_inr": rng.uniform(300, 5000, 20).round(2),
        }
    )
    bill = pd.concat([bill, extra], ignore_index=True)
    issues["billing_without_order"] = 20
    return bill, issues


def build_targets(clean: pd.DataFrame) -> pd.DataFrame:
    """Targets are set ~5% above each branch's typical monthly volume, with an
    on-time-delivery target of 90% (Tier-1 branches) or 88% (Tier-2)."""
    rows = []
    for month in ["2026-07", "2026-08", "2026-09"]:
        for b in BRANCHES:
            expected = len(clean) / 3 * BRANCH_WEIGHT[BRANCHES.index(b)]
            rows.append(
                {
                    "month": month,
                    "branch": b,
                    "target_orders": int(round(expected * 1.05, -1)),
                    "target_revenue_inr": int(round(expected * 1.05 * 2700, -4)),
                    "target_on_time_pct": 0.90 if b in ("Pune", "Mumbai") else 0.88,
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    rng = np.random.default_rng(SEED)
    RAW.mkdir(parents=True, exist_ok=True)
    clean = build_clean_orders(rng)
    billing, bill_issues = build_billing(clean, rng)
    ops, ops_issues = inject_ops_issues(clean, rng)
    targets = build_targets(clean)

    ops.to_csv(RAW / "ops_orders_export.csv", index=False)
    billing.to_csv(RAW / "finance_billing.csv", index=False)
    targets.to_csv(RAW / "monthly_targets.csv", index=False)
    (RAW / "injected_issues.json").write_text(json.dumps({**ops_issues, **bill_issues}, indent=2))
    print(f"ops rows: {len(ops):,} | billing rows: {len(billing):,} | targets: {len(targets)}")
    print("injected issues:", {**ops_issues, **bill_issues})


if __name__ == "__main__":
    main()
