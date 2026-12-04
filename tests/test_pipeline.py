"""Tests: run with  python -m pytest -q  (after src/run_all.py has produced output/)."""

import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"


@pytest.fixture(scope="module")
def clean():
    return pd.read_csv(OUT / "clean_orders.csv")


@pytest.fixture(scope="module")
def injected():
    return json.loads((ROOT / "data/raw/injected_issues.json").read_text())


def test_no_duplicate_orders(clean):
    assert clean["order_id"].is_unique


def test_only_standard_branches_and_statuses(clean):
    assert set(clean["branch"]) == {"Pune", "Mumbai", "Nashik", "Nagpur", "Aurangabad"}
    assert set(clean["status"]) <= {"Delivered", "Returned", "Cancelled", "In Transit"}


def test_no_invalid_values_reach_kpis(clean):
    assert (clean["order_value_inr"] > 0).all()
    assert clean["tat_hrs"].dropna().ge(0).all()


def test_every_injected_issue_is_caught(injected):
    log = pd.read_csv(OUT / "validation_log.csv").set_index("check")["rows_affected"]
    assert log["Exact duplicate rows removed"] == injected["exact_duplicate_rows"]
    assert log["missing_branch"] == injected["missing_branch"]
    assert log["non_positive_order_value"] == injected["zero_or_negative_value"]
    assert log["delivered_before_dispatched"] == injected["delivered_before_dispatched"]
    assert log["delivered_without_delivery_time"] == injected["delivered_without_timestamp"]


def test_reconciliation_counts(injected):
    rs = pd.read_csv(OUT / "reconciliation_summary.csv").set_index("recon_status")["records"]
    assert rs["Missing in billing"] == injected["orders_missing_in_billing"]
    assert rs["Invoice without order"] == injected["billing_without_order"]
    # injected billing mismatches + billable orders whose ops value was corrupted
    assert rs["Amount mismatch"] >= injected["billing_amount_mismatch"]


def test_rows_balance():
    s = json.loads((OUT / "run_summary.json").read_text())
    assert s["unique_orders_after_dedup"] == s["valid_orders_for_kpis"] + s["exception_rows"]


def test_monthly_sums_to_quarter():
    m = pd.read_csv(OUT / "monthly_mis.csv")
    s = json.loads((OUT / "run_summary.json").read_text())["quarter_kpis"]
    assert m["orders"].sum() == s["orders"]
    assert abs(m["net_revenue_inr"].sum() - s["net_revenue_inr"]) < 0.01


def test_daily_weekly_monthly_agree():
    d, w, m = (pd.read_csv(OUT / f"{k}_mis.csv") for k in ("daily", "weekly", "monthly"))
    assert d["orders"].sum() == w["orders"].sum() == m["orders"].sum()
    assert abs(d["net_revenue_inr"].sum() - m["net_revenue_inr"].sum()) < 0.01


def test_revenue_bridge_adds_up():
    b = pd.read_csv(OUT / "revenue_bridge.csv")
    assert (b["bridge_check_inr"].abs() < 0.01).all()


def test_readme_numbers_match_this_run():
    """The README must not drift from the actual outputs."""
    s = json.loads((OUT / "run_summary.json").read_text())
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    expected = [
        f"{s['raw_ops_rows']:,} → {s['unique_orders_after_dedup']:,}",
        f"{s['exception_rows']} rows",
        f"{s['valid_orders_for_kpis']:,}",
        f"{s['reconciliation']['Matched']:,} matched",
        f"{s['reconciliation']['Amount mismatch']} amount mismatches",
        f"{s['reconciliation']['Missing in billing']} orders not invoiced",
    ]
    missing = [e for e in expected if e not in readme]
    assert not missing, f"README is out of date: {missing}"
