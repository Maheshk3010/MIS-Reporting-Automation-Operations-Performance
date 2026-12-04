"""Analysis layer on top of the clean data: period flags, late-delivery aging,
revenue variance bridge and the auto-generated management summary."""

from __future__ import annotations

import pandas as pd

from config import LATE_BUCKET_LABELS, LATE_BUCKETS_HRS, PERIOD_END, PERIOD_START, PLANNED_AOV_INR


def flag_partial_weeks(weekly: pd.DataFrame, clean: pd.DataFrame) -> pd.DataFrame:
    """Add days_in_period and is_full_week, so partial first/last weeks are not
    read as real drops or spikes in volume."""
    days = pd.date_range(PERIOD_START, PERIOD_END)
    iso = days.isocalendar()
    wk = (iso["year"].astype(str) + "-W" + iso["week"].astype(str).str.zfill(2)).value_counts()
    out = weekly.copy()
    out["days_in_period"] = out["iso_week"].map(wk).astype(int)
    out["is_full_week"] = out["days_in_period"] == 7
    return out


def add_mom(monthly_total: pd.DataFrame) -> pd.DataFrame:
    """Month-over-month change for the company total."""
    m = monthly_total.sort_values("month").copy()
    m["orders_mom_pct"] = m["orders"].pct_change()
    m["net_revenue_mom_pct"] = m["net_revenue_inr"].pct_change()
    m["on_time_mom_pts"] = m["on_time_delivery_rate"].diff() * 100
    m["avg_tat_mom_hrs"] = m["avg_tat_hrs"].diff()
    return m


def late_aging(clean: pd.DataFrame) -> pd.DataFrame:
    """How late were the late deliveries? Branch x late-by bucket."""
    late = clean[clean["on_time"] == 0].copy()
    late["late_by_hrs"] = late["tat_hrs"] - late["promised_tat_hrs"]
    late["late_bucket"] = pd.cut(late["late_by_hrs"], LATE_BUCKETS_HRS, labels=LATE_BUCKET_LABELS, right=True)
    t = pd.crosstab(late["branch"], late["late_bucket"], dropna=False)
    t["late_orders"] = t.sum(axis=1)
    t["median_late_by_hrs"] = late.groupby("branch")["late_by_hrs"].median().round(1)
    return t.reset_index()


def revenue_bridge(clean: pd.DataFrame, targets: pd.DataFrame) -> pd.DataFrame:
    """Explain Target revenue -> Actual net revenue per month in four effects:
      volume      = (actual orders - target orders) x planned AOV
      price (AOV) = actual orders x (actual AOV of all valid orders - planned AOV)
      cancelled   = value of cancelled orders (never earns revenue)
      returned    = value of returned orders (refunded)
      cut-off     = value of orders still in transit at period end (earned next period)
    Target + volume + price - cancelled - returned - cut-off = Actual (identity holds exactly)."""
    t = targets.groupby("month")[["target_orders", "target_revenue_inr"]].sum()
    rows = []
    for month, g in clean.groupby("month"):
        tgt_rev = float(t.loc[month, "target_revenue_inr"])
        tgt_orders = int(t.loc[month, "target_orders"])
        n = len(g)
        gross = g["order_value_inr"].sum()
        aov = gross / n
        planned_rev_at_target = tgt_orders * PLANNED_AOV_INR
        target_basis_gap = tgt_rev - planned_rev_at_target  # rounding in the target-setting
        volume = (n - tgt_orders) * PLANNED_AOV_INR
        price = n * (aov - PLANNED_AOV_INR)
        cancelled = g.loc[g["status"] == "Cancelled", "order_value_inr"].sum()
        returned = g.loc[g["status"] == "Returned", "order_value_inr"].sum()
        cutoff = g.loc[g["status"] == "In Transit", "order_value_inr"].sum()
        actual = g.loc[g["status"] == "Delivered", "order_value_inr"].sum()
        rows.append(
            {
                "month": month,
                "target_revenue_inr": tgt_rev,
                "target_rounding_inr": -target_basis_gap,
                "volume_effect_inr": volume,
                "aov_effect_inr": price,
                "cancelled_inr": -cancelled,
                "returned_inr": -returned,
                "in_transit_cutoff_inr": -cutoff,
                "actual_net_revenue_inr": actual,
                "actual_aov_inr": aov,
            }
        )
    b = pd.DataFrame(rows)
    parts = ["target_revenue_inr", "target_rounding_inr", "volume_effect_inr", "aov_effect_inr",
             "cancelled_inr", "returned_inr", "in_transit_cutoff_inr"]
    b["bridge_check_inr"] = (b[parts].sum(axis=1) - b["actual_net_revenue_inr"]).round(2)
    assert (b["bridge_check_inr"].abs() < 0.01).all(), "revenue bridge does not add up"
    return b


def inr(x: float) -> str:
    """Indian-style amount: 2.61 crore / 4.75 lakh / 49,952."""
    a = abs(x)
    if a >= 1e7:
        return f"₹{a / 1e7:.2f} crore"
    if a >= 1e5:
        return f"₹{a / 1e5:.2f} lakh"
    return f"₹{a:,.0f}"


def management_summary(summary: dict, mom: pd.DataFrame, tva: pd.DataFrame, aging: pd.DataFrame,
                       bridge: pd.DataFrame, recon: pd.DataFrame, exceptions: pd.DataFrame) -> list[str]:
    """Rule-based commentary: every sentence is computed from the outputs (no hand-typed numbers)."""
    q = summary["quarter_kpis"]
    last = mom.iloc[-1]
    prev = mom.iloc[-2]
    lines = [
        f"Q3 2026: {int(q['orders']):,} valid orders, net revenue {inr(q['net_revenue_inr'])}, "
        f"on-time delivery {q['on_time_delivery_rate']:.1%}, cancellation rate {q['cancellation_rate']:.1%}.",
        f"{last['month']} vs {prev['month']}: orders {last['orders_mom_pct']:+.1%}, on-time delivery "
        f"{last['on_time_mom_pts']:+.1f} pts, average TAT {last['avg_tat_mom_hrs']:+.1f} h.",
    ]
    missed = tva[tva["sla_status"] == "Missed"]
    always = [b for b, g in tva.groupby("branch") if (g["sla_status"] == "Missed").all()]
    if always:
        worst = missed.sort_values("on_time_gap_pts").iloc[0]
        lines.append(
            f"SLA missed in all months by: {', '.join(always)}. Largest gap: {worst['branch']} in {worst['month']} "
            f"({worst['actual_on_time_pct']:.1%} vs target {worst['target_on_time_pct']:.0%})."
        )
    met = [b for b, g in tva.groupby("branch") if (g["sla_status"] == "Met").all()]
    if met:
        lines.append(f"SLA met in every month by: {', '.join(met)}.")
    a = aging.set_index("branch")
    top = a["late_orders"].idxmax()
    over_24 = a["24-48 h"] + a["48 h+"]
    worst_tail = over_24.idxmax()
    lines.append(
        f"Most late deliveries: {top} ({int(a.loc[top, 'late_orders'])} orders, median {a.loc[top, 'median_late_by_hrs']} h late). "
        f"Longest delays: {worst_tail}, with {int(over_24[worst_tail])} orders more than 24 h late."
    )
    lb = bridge.iloc[-1]
    lines.append(
        f"{lb['month']} revenue: {inr(lb['actual_net_revenue_inr'])} vs target {inr(lb['target_revenue_inr'])}. "
        f"Gap drivers: orders in transit at month end ({inr(lb['in_transit_cutoff_inr'])}, earned next month), "
        f"returns ({inr(lb['returned_inr'])}), lower average order value ({inr(lb['aov_effect_inr'])}) "
        f"and cancellations ({inr(lb['cancelled_inr'])})."
    )
    r = recon.set_index("recon_status")
    lines.append(
        f"Billing: {int(r.loc['Missing in billing', 'records'])} shipped orders not invoiced "
        f"({inr(r.loc['Missing in billing', 'ops_value_inr'])}); {int(r.loc['Amount mismatch', 'records'])} amount mismatches; "
        f"{int(r.loc['Invoice without order', 'records'])} invoices with no order."
    )
    lines.append(
        f"Data quality: {len(exceptions)} rows ({len(exceptions) / summary['unique_orders_after_dedup']:.1%}) excluded; "
        f"top issue '{exceptions['exception_reason'].value_counts().idxmax()}'."
    )
    actions = []
    if always:
        actions.append(f"Review last-mile capacity in {' and '.join(always)} before the festive peak.")
    actions.append("Finance to raise invoices for the un-billed orders and investigate amount mismatches.")
    actions.append("Ops data-entry teams to clear the exception list at source before next month's run.")
    return lines + ["Recommended actions:"] + [f"- {x}" for x in actions]
