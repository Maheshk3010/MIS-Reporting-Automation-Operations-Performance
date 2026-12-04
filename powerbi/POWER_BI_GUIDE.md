# Power BI dashboard — build guide (not yet built)

A `.pbix` file is **not** part of this repository yet. This guide lists the model and measures needed to build the dashboard from the pipeline outputs.

## Data model
- `clean_orders` ← `output/clean_orders.csv` (fact table)
- `targets` ← `data/raw/monthly_targets.csv`
- `Branch` dimension (Pune, Mumbai, Nashik, Nagpur, Aurangabad) and a `Date` table (1 Jul – 30 Sep 2026, with a Month column `YYYY-MM`)
- Relationships: `clean_orders[branch]` → `Branch[branch]`; `clean_orders[order_date]` → `Date[Date]`; `targets[branch]` → `Branch[branch]`; `targets[month]` → `Date[Month]` (many-to-many through Month, or build a Month dimension)

## DAX measures
```DAX
Orders = COUNTROWS ( clean_orders )
Delivered = CALCULATE ( [Orders], clean_orders[status] = "Delivered" )
Returned = CALCULATE ( [Orders], clean_orders[status] = "Returned" )
Cancelled = CALCULATE ( [Orders], clean_orders[status] = "Cancelled" )
Cancellation Rate = DIVIDE ( [Cancelled], [Orders] )
Return Rate = DIVIDE ( [Returned], [Delivered] + [Returned] )
On-time % = DIVIDE ( SUM ( clean_orders[on_time] ), SUM ( clean_orders[tat_measured] ) )
Avg TAT (hrs) = CALCULATE ( AVERAGE ( clean_orders[tat_hrs] ), clean_orders[tat_measured] = 1 )
Net Revenue = CALCULATE ( SUM ( clean_orders[order_value_inr] ), clean_orders[status] = "Delivered" )
Target Orders = SUM ( targets[target_orders] )
Target Revenue = SUM ( targets[target_revenue_inr] )
Target On-time % = AVERAGE ( targets[target_on_time_pct] )
Orders Achievement = DIVIDE ( [Orders], [Target Orders] )
Revenue Achievement = DIVIDE ( [Net Revenue], [Target Revenue] )
SLA Status = IF ( [On-time %] >= [Target On-time %], "Met", "Missed" )
```

## Suggested pages
1. **Overview**: KPI cards (Orders, Net Revenue, On-time %, Cancellation Rate), monthly trend, branch table with SLA status.
2. **Target vs Actual**: branch × month matrix with conditional formatting on achievement and SLA.
3. **Data quality**: exception counts by rule and branch (`output/exceptions.csv`) and reconciliation status (`output/reconciliation_summary.csv`).

**Validation step:** every card must match the `Checks` sheet in `output/MIS_Report_Q3_2026.xlsx` (for example Orders = 11,458 and On-time % = 85.2%).
