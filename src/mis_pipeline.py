"""MIS reporting pipeline: Source -> Clean -> Validate -> Reconcile -> KPI -> Report.

Run:  python src/mis_pipeline.py
Reads data/raw/*.csv and writes:
  output/clean_orders.csv, output/exceptions.csv, output/validation_log.csv,
  output/reconciliation_detail.csv, output/reconciliation_summary.csv,
  output/daily_mis.csv, output/weekly_mis.csv, output/monthly_mis.csv,
  output/target_vs_actual.csv, output/revenue_bridge.csv,
  output/late_delivery_aging.csv, output/management_summary.txt, output/run_summary.json
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from analysis import add_mom, flag_partial_weeks, late_aging, management_summary, revenue_bridge
from config import AMOUNT_TOLERANCE_INR, EXCEPTION_ACTIONS, PERIOD_END_TS, PERIOD_START

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "output"

BRANCH_MAP = {  # every spelling seen in the source -> standard name
    "pune": "Pune",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "nashik": "Nashik",
    "nasik": "Nashik",
    "nagpur": "Nagpur",
    "aurangabad": "Aurangabad",
    "chhatrapati sambhajinagar": "Aurangabad",
}
VALID_STATUS = {"Delivered", "Returned", "Cancelled", "In Transit"}
BILLABLE_STATUS = {"Delivered", "Returned", "In Transit"}


# ----------------------------------------------------------------------------- 1. Source
def load_sources() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ops = pd.read_csv(RAW / "ops_orders_export.csv", dtype=str)
    billing = pd.read_csv(RAW / "finance_billing.csv", dtype={"order_id": str, "invoice_no": str})
    targets = pd.read_csv(RAW / "monthly_targets.csv")
    return ops, billing, targets


# ----------------------------------------------------------------------------- 2. Clean
def clean_orders(ops: pd.DataFrame, log: list[dict]) -> pd.DataFrame:
    df = ops.copy()
    rows_in = len(df)

    before = len(df)
    df = df.drop_duplicates()
    log.append({"step": "Clean", "check": "Exact duplicate rows removed", "rows_affected": before - len(df)})

    before = len(df)
    df = df.drop_duplicates(subset="order_id", keep="first")
    log.append({"step": "Clean", "check": "Duplicate order_id removed (kept first)", "rows_affected": before - len(df)})

    raw_branch = df["branch"].copy()
    key = df["branch"].str.strip().str.lower()
    df["branch"] = key.map(BRANCH_MAP)
    changed = (raw_branch.notna() & (raw_branch != df["branch"])).sum()
    log.append({"step": "Clean", "check": "Branch names standardised", "rows_affected": int(changed)})
    unmapped = raw_branch.notna() & df["branch"].isna()
    if unmapped.any():
        raise ValueError(f"Unmapped branch names: {sorted(raw_branch[unmapped].unique())}")

    raw_status = df["status"].copy()
    df["status"] = df["status"].str.strip().str.title()
    log.append({"step": "Clean", "check": "Status case standardised", "rows_affected": int((raw_status != df["status"]).sum())})

    for col in ["order_created_at", "dispatched_at", "delivered_at"]:
        df[col] = pd.to_datetime(df[col], format="%d-%m-%Y %H:%M", errors="raise")
    df["order_value_inr"] = pd.to_numeric(df["order_value_inr"], errors="raise")
    df["promised_tat_hrs"] = pd.to_numeric(df["promised_tat_hrs"], errors="raise")

    log.append({"step": "Clean", "check": f"Rows in -> rows after de-duplication ({rows_in} -> {len(df)})", "rows_affected": rows_in - len(df)})
    return df.reset_index(drop=True)


# ----------------------------------------------------------------------------- 3. Validate
RULES = {
    "missing_branch": lambda d: d["branch"].isna(),
    "invalid_status": lambda d: ~d["status"].isin(VALID_STATUS),
    "non_positive_order_value": lambda d: d["order_value_inr"] <= 0,
    "delivered_before_dispatched": lambda d: d["delivered_at"].notna() & d["dispatched_at"].notna() & (d["delivered_at"] < d["dispatched_at"]),
    "delivered_without_delivery_time": lambda d: d["status"].isin(["Delivered", "Returned"]) & d["delivered_at"].isna(),
    "cancelled_but_dispatched": lambda d: (d["status"] == "Cancelled") & d["dispatched_at"].notna(),
    "order_date_outside_period": lambda d: ~d["order_created_at"].between(PERIOD_START, PERIOD_END_TS),
}


def validate(df: pd.DataFrame, log: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    reasons = pd.Series("", index=df.index)
    for name, rule in RULES.items():
        mask = rule(df)
        log.append({"step": "Validate", "check": name, "rows_affected": int(mask.sum())})
        reasons[mask] = reasons[mask] + name + "; "
    bad = reasons != ""
    exceptions = df[bad].assign(exception_reason=reasons[bad].str.rstrip("; "))
    first_rule = exceptions["exception_reason"].str.split("; ").str[0]
    exceptions["action_owner"] = first_rule.map(lambda r: EXCEPTION_ACTIONS[r][0])
    exceptions["suggested_action"] = first_rule.map(lambda r: EXCEPTION_ACTIONS[r][1])
    valid = df[~bad].copy()
    log.append({"step": "Validate", "check": "Rows moved to exception list (excluded from KPIs)", "rows_affected": int(bad.sum())})
    return valid.reset_index(drop=True), exceptions.reset_index(drop=True)


# ----------------------------------------------------------------------------- 4. Reconcile
def reconcile(all_orders: pd.DataFrame, billing: pd.DataFrame, log: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compare every billable order in the ops system with the finance invoices.
    Uses the de-duplicated order list (before validation), because finance must
    match what operations recorded, including orders that failed validation."""
    ops_b = all_orders[all_orders["status"].isin(BILLABLE_STATUS)][["order_id", "branch", "status", "order_value_inr"]]
    m = ops_b.merge(billing, on="order_id", how="outer", indicator=True)
    diff = (m["order_value_inr"] - m["invoice_amount_inr"]).round(2)
    m["difference_inr"] = diff
    m["recon_status"] = np.select(
        [m["_merge"] == "left_only", m["_merge"] == "right_only", diff.abs() > AMOUNT_TOLERANCE_INR],
        ["Missing in billing", "Invoice without order", "Amount mismatch"],
        default="Matched",
    )
    detail = m.drop(columns="_merge")
    summary = (
        detail.groupby("recon_status")
        .agg(records=("recon_status", "size"), ops_value_inr=("order_value_inr", "sum"), billed_value_inr=("invoice_amount_inr", "sum"))
        .reset_index()
    )
    summary["difference_inr"] = summary["ops_value_inr"] - summary["billed_value_inr"]
    for _, r in summary.iterrows():
        log.append({"step": "Reconcile", "check": r["recon_status"], "rows_affected": int(r["records"])})
    return detail, summary


# ----------------------------------------------------------------------------- 5. KPI
def add_kpi_fields(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["order_date"] = d["order_created_at"].dt.normalize()
    d["month"] = d["order_created_at"].dt.strftime("%Y-%m")
    iso = d["order_created_at"].dt.isocalendar()
    d["iso_week"] = iso["year"].astype(str) + "-W" + iso["week"].astype(str).str.zfill(2)
    d["tat_hrs"] = ((d["delivered_at"] - d["order_created_at"]).dt.total_seconds() / 3600).round(2)
    d["tat_measured"] = d["tat_hrs"].notna().astype(int)
    d["on_time"] = np.where(d["tat_measured"] == 1, (d["tat_hrs"] <= d["promised_tat_hrs"]).astype(int), np.nan)
    return d


def kpis(group: pd.DataFrame) -> pd.Series:
    n = len(group)
    delivered = (group["status"] == "Delivered").sum()
    returned = (group["status"] == "Returned").sum()
    cancelled = (group["status"] == "Cancelled").sum()
    measured = group["tat_measured"].sum()
    return pd.Series(
        {
            "orders": n,
            "delivered": delivered,
            "returned": returned,
            "cancelled": cancelled,
            "in_transit": (group["status"] == "In Transit").sum(),
            "cancellation_rate": cancelled / n if n else np.nan,
            "return_rate": returned / (delivered + returned) if (delivered + returned) else np.nan,
            "on_time_delivery_rate": group["on_time"].sum() / measured if measured else np.nan,
            "avg_tat_hrs": group.loc[group["tat_measured"] == 1, "tat_hrs"].mean(),
            "net_revenue_inr": group.loc[group["status"] == "Delivered", "order_value_inr"].sum(),
        }
    )


def build_mis(d: pd.DataFrame) -> dict[str, pd.DataFrame]:
    def agg(keys):
        return d.groupby(keys).apply(kpis, include_groups=False).reset_index()

    return {
        "daily": agg(["order_date", "branch"]),
        "weekly": agg(["iso_week", "branch"]),
        "monthly": agg(["month", "branch"]),
        "monthly_total": agg(["month"]),
    }


def target_vs_actual(monthly: pd.DataFrame, targets: pd.DataFrame) -> pd.DataFrame:
    t = targets.merge(monthly, on=["month", "branch"], how="left")
    out = pd.DataFrame(
        {
            "month": t["month"],
            "branch": t["branch"],
            "target_orders": t["target_orders"],
            "actual_orders": t["orders"],
            "orders_achievement": t["orders"] / t["target_orders"],
            "target_revenue_inr": t["target_revenue_inr"],
            "actual_net_revenue_inr": t["net_revenue_inr"],
            "revenue_achievement": t["net_revenue_inr"] / t["target_revenue_inr"],
            "target_on_time_pct": t["target_on_time_pct"],
            "actual_on_time_pct": t["on_time_delivery_rate"],
            "on_time_gap_pts": (t["on_time_delivery_rate"] - t["target_on_time_pct"]) * 100,
        }
    )
    out["sla_status"] = np.where(out["actual_on_time_pct"] >= out["target_on_time_pct"], "Met", "Missed")
    return out


# ----------------------------------------------------------------------------- 6. Report
def main() -> dict:
    OUT.mkdir(exist_ok=True)
    log: list[dict] = []
    ops, billing, targets = load_sources()
    log.append({"step": "Source", "check": "Ops export rows loaded", "rows_affected": len(ops)})
    log.append({"step": "Source", "check": "Billing rows loaded", "rows_affected": len(billing)})

    deduped = clean_orders(ops, log)
    valid, exceptions = validate(deduped, log)
    recon_detail, recon_summary = reconcile(deduped, billing, log)
    d = add_kpi_fields(valid)
    mis = build_mis(d)
    tva = target_vs_actual(mis["monthly"], targets)
    mis["weekly"] = flag_partial_weeks(mis["weekly"], d)
    mis["monthly_total"] = add_mom(mis["monthly_total"])
    aging = late_aging(d)
    bridge = revenue_bridge(d, targets)

    d.to_csv(OUT / "clean_orders.csv", index=False)
    exceptions.to_csv(OUT / "exceptions.csv", index=False)
    pd.DataFrame(log).to_csv(OUT / "validation_log.csv", index=False)
    recon_detail.to_csv(OUT / "reconciliation_detail.csv", index=False)
    recon_summary.to_csv(OUT / "reconciliation_summary.csv", index=False)
    for k in ("daily", "weekly", "monthly", "monthly_total"):
        mis[k].to_csv(OUT / f"{k}_mis.csv", index=False)
    tva.to_csv(OUT / "target_vs_actual.csv", index=False)
    aging.to_csv(OUT / "late_delivery_aging.csv", index=False)
    bridge.to_csv(OUT / "revenue_bridge.csv", index=False)

    summary = {
        "raw_ops_rows": len(ops),
        "unique_orders_after_dedup": len(deduped),
        "exception_rows": len(exceptions),
        "valid_orders_for_kpis": len(valid),
        "reconciliation": recon_summary.set_index("recon_status")["records"].astype(int).to_dict(),
        "quarter_kpis": kpis(d).round(4).to_dict(),
        "branch_months_sla_met": int((tva["sla_status"] == "Met").sum()),
        "branch_months_total": len(tva),
    }
    lines = management_summary(summary, mis["monthly_total"], tva, aging, bridge, recon_summary, exceptions)
    (OUT / "management_summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary["management_summary"] = lines
    (OUT / "run_summary.json").write_text(json.dumps(summary, indent=2, default=float))
    return summary


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, default=float))
