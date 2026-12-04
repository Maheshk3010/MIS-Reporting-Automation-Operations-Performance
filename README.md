# MIS Reporting Automation & Operations Performance

Monthly MIS for a 5-branch order-fulfilment business, built in Python, SQL and Excel. The pipeline takes three raw exports (operations orders, finance invoices and branch targets), cleans and validates them, reconciles operations against billing, and produces daily, weekly and monthly MIS with target-vs-actual and SLA tracking.

**About the data:** the company (SwiftServe Fulfilment) is fictional and the data is synthetic. I wrote `src/generate_data.py` to create one quarter of orders (Jul–Sep 2026) and deliberately added the kind of problems real exports have, such as duplicate rows, branch names spelled five different ways and invoices that don't match orders. The numbers below come from that data, so they show how the reporting works, not how a real company performed.

![On-time delivery vs target](docs/images/on_time_vs_target.png)

## The problem

Every month an MIS analyst gets three files that don't agree with each other: an order export from the operations system, an invoice export from finance, and the targets sheet from management. Before anything can be reported, someone has to remove duplicates, fix branch names, decide what to do with bad rows and check that every shipped order was billed. Done by hand, this takes time and the result is hard to trust.

The goal was a process that can be re-run every month and answers four questions:
1. Did each branch hit its order, revenue and on-time-delivery targets?
2. Is performance getting better or worse week by week?
3. Do operations and finance agree on what was shipped and billed?
4. Which records are wrong, and who needs to fix them?

## Data

| File | Rows | What it contains |
|---|---|---|
| `data/raw/ops_orders_export.csv` | 11,588 | Order ID, created / dispatched / delivered time (DD-MM-YYYY text), branch, channel, category, order value, status, promised TAT |
| `data/raw/finance_billing.csv` | 11,058 | Invoice number, order ID, invoice date, invoice amount |
| `data/raw/monthly_targets.csv` | 15 | Order, revenue and on-time targets per branch per month |

The problems added to the data are listed in `data/raw/injected_issues.json`. Column meanings are in [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md).

## How it works

**Source → Clean → Validate → Reconcile → KPI → Report**

1. **Clean.** Remove exact duplicates and map every branch spelling ("Bombay", "Nasik", "PUNE ") to one standard name. If a new, unknown spelling appears, the script stops with an error instead of quietly dropping the rows. Statuses are standardised and dates are parsed in a strict format.
2. **Validate.** Seven rules, such as "delivery time is before dispatch time" and "order value is zero or negative". Rows that fail go to an exception list with the reason, the team responsible and the fix. They are not counted in the KPIs.
3. **Reconcile.** Every billable order (delivered, returned or in transit) is matched to finance invoices on order ID and sorted into matched, amount mismatch (more than ₹1 difference), missing in billing, or invoice without an order.
4. **KPIs.** Orders, cancellation rate, return rate, turnaround time (TAT), on-time delivery % and net revenue. The definitions are written down in [`docs/KPI_DEFINITIONS.md`](docs/KPI_DEFINITIONS.md).
5. **Report.** Daily, weekly and monthly MIS by branch; target vs actual; a revenue bridge explaining the gap to target; late-delivery ageing; and a short management summary.

To make sure the numbers can be trusted, the same KPIs are calculated three ways: pandas, SQL (`src/sql_crosscheck.py` fails if SQL and pandas differ), and Excel formulas (the workbook's **Checks** sheet compares them).

## Results from this run

| | |
|---|---|
| Rows received → unique orders | 11,588 → 11,528 (60 duplicate rows removed) |
| Fixed during cleaning | 461 branch names, 230 statuses |
| Excluded by validation | 70 rows (0.6%), each with a reason and an owner |
| Orders used for KPIs | 11,458 |
| Reconciliation | 10,966 matched, 72 amount mismatches, 40 orders not invoiced (₹1.30 lakh), 20 invoices with no order (₹49,952) |
| Checks | pandas, SQL and Excel agree; 10 automated tests pass |

The data generator added 55 billing amount errors, but reconciliation found 72. The other 17 are orders whose value was already wrong in the operations export (zero or negative). Validation caught those same rows, so two separate checks pointed to the same problem.

## What the MIS shows

- **September got worse.** On-time delivery was 87.6% in July and 88.0% in August, then fell to 80.2% in September as orders went up 11.3% and average TAT rose from 44.4 to 47.3 hours.
- **Mumbai and Nagpur missed the SLA every month.** Mumbai was 74.1% for the quarter against a 90% target. Nagpur was 70.5% against 88%, and only 58.8% in September. Nagpur also has the longest delays: 22 orders arrived more than 24 hours late. Pune, Nashik and Aurangabad met their target every month.
- **Order volume was close to target, but revenue was not.** Orders reached 87–107% of target; net revenue reached only 65–90%. The revenue bridge breaks down the September gap (₹87.99 lakh actual vs ₹1.09 crore target): orders still in transit at month end (₹7.47 lakh, which will count in October), returns (₹5.69 lakh), a lower average order value than planned (₹4.75 lakh) and cancellations (₹4.24 lakh).
- **₹1.30 lakh of shipped orders was never invoiced** (40 orders). In practice this list would go to finance.

![Weekly trend](docs/images/weekly_on_time_trend.png)

## Outputs

- `output/MIS_Report_Q3_2026.xlsx` — the MIS workbook. Summary (KPIs, chart and commentary), Monthly_MIS and Target_vs_Actual use live `COUNTIFS` / `SUMIFS` / `AVERAGEIFS` formulas on the clean data. It also has Checks, Weekly and Daily MIS, Validation_Log, Exceptions, Reconciliation, Revenue_Bridge, Late_Aging and KPI definitions.
- `output/management_summary.txt` — the summary text. Every number in it is calculated, none is typed by hand.
- `output/*.csv` and `output/sql_results/` — the same results as CSV, and the SQL query results.

![Data quality](docs/images/data_quality.png)

## Run it

```bash
pip install -r requirements.txt
python src/run_all.py     # generate data → pipeline → SQL check → Excel → charts
python -m pytest -q
```

Tested with Python 3.13, pandas 2.x and openpyxl 3.1.

## Tools

Python (pandas, NumPy, openpyxl, matplotlib), SQL (SQLite: CTEs, `CASE`, `LAG()` window function, outer-join reconciliation), Excel (`COUNTIFS`, `SUMIFS`, `AVERAGEIFS`, `IFERROR`, conditional formatting, charts), pytest.

## Limitations and next steps

- The data is synthetic. Branch performance and targets come from settings in the generator, so the findings show the method rather than a real business.
- Only one quarter, so there is no comparison with the same period last year.
- The workbook is rebuilt by Python. In a live setup I would load the monthly export with Power Query and keep the formulas as they are.
- The Power BI dashboard is not built yet. The data model and DAX measures are ready in [`powerbi/POWER_BI_GUIDE.md`](powerbi/POWER_BI_GUIDE.md).
- The SLA covers delivery time only. Dispatch SLA and first-attempt delivery are not tracked.

## Folder structure

```
src/        generate_data.py, config.py, mis_pipeline.py, analysis.py,
            sql_crosscheck.py, build_excel_mis.py, make_charts.py, run_all.py
sql/        01_schema.sql to 06_exception_summary.sql
data/raw/   the three source files + injected_issues.json
output/     MIS workbook, CSV outputs, SQL results, management summary
docs/       KPI definitions, data dictionary, charts
powerbi/    Power BI build guide (model + DAX)
tests/      pytest checks
```
