"""Load pipeline outputs into SQLite, run every query in sql/, and check that the
SQL results match the Python (pandas) results exactly.

Run after mis_pipeline.py:  python src/sql_crosscheck.py
Writes output/mis.sqlite and output/sql_results/*.csv
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
SQL = ROOT / "sql"


def build_db() -> sqlite3.Connection:
    db = OUT / "mis.sqlite"
    db.unlink(missing_ok=True)
    con = sqlite3.connect(db)
    con.executescript((SQL / "01_schema.sql").read_text())
    clean = pd.read_csv(OUT / "clean_orders.csv")
    cols = [c for c in pd.read_sql("SELECT * FROM clean_orders LIMIT 0", con).columns]
    clean[cols].to_sql("clean_orders", con, if_exists="append", index=False)
    pd.read_csv(ROOT / "data/raw/finance_billing.csv").to_sql("billing", con, if_exists="append", index=False)
    pd.read_csv(ROOT / "data/raw/monthly_targets.csv").to_sql("monthly_targets", con, if_exists="append", index=False)
    # ops_all = every de-duplicated order (valid + exceptions), used for reconciliation
    exc = pd.read_csv(OUT / "exceptions.csv")
    extra = ["exception_reason", "action_owner", "suggested_action"]
    base_cols = exc.columns.drop(extra)
    pd.concat([clean[base_cols], exc[base_cols]]).to_sql("ops_all", con, index=False)
    exc.to_sql("exceptions", con, index=False)
    return con


def main() -> None:
    con = build_db()
    res_dir = OUT / "sql_results"
    res_dir.mkdir(exist_ok=True)
    results = {}
    for f in sorted(SQL.glob("0[2-6]_*.sql")):
        results[f.stem] = pd.read_sql(f.read_text(), con)
        results[f.stem].to_csv(res_dir / f"{f.stem}.csv", index=False)

    # --- compare with pandas
    py = pd.read_csv(OUT / "monthly_mis.csv")
    sq = results["02_monthly_branch_kpis"]
    for col in ["orders", "delivered", "returned", "cancelled"]:
        assert (py[col].astype(int).values == sq[col].values).all(), col
    for col, dp in [("cancellation_rate", 4), ("return_rate", 4), ("on_time_delivery_rate", 4), ("avg_tat_hrs", 2), ("net_revenue_inr", 2)]:
        assert np.allclose(py[col].round(dp), sq[col], atol=10 ** -dp), col

    py_recon = pd.read_csv(OUT / "reconciliation_summary.csv").set_index("recon_status")["records"]
    sq_recon = results["05_reconciliation_check"].set_index("recon_status")["records"]
    assert py_recon.sort_index().equals(sq_recon.sort_index()), (py_recon, sq_recon)

    key = ["month", "branch"]
    py_tva = pd.read_csv(OUT / "target_vs_actual.csv").sort_values(key).reset_index(drop=True)
    sq_tva = results["03_target_vs_actual"].sort_values(key).reset_index(drop=True)
    assert (py_tva["sla_status"] == sq_tva["sla_status"]).all()
    assert np.allclose(py_tva["orders_achievement"].round(4), sq_tva["orders_achievement"], atol=1e-4)
    print("SQL cross-check passed: monthly KPIs, target-vs-actual and reconciliation match pandas exactly.")


if __name__ == "__main__":
    main()
