# Data dictionary

## ops_orders_export.csv (operations system)
| Column | Type | Description |
|---|---|---|
| order_id | text | Unique order reference (SS + number) |
| order_created_at | text, DD-MM-YYYY HH:MM | When the customer placed the order |
| branch | text | Fulfilling branch. Raw file has spelling variants and some blanks |
| channel | text | Website, Mobile App, Marketplace, Phone |
| category | text | Electronics, Home, Fashion, Grocery, Books |
| order_value_inr | number | Order value in INR. Raw file has some zero/negative values |
| status | text | Delivered, Returned, Cancelled, In Transit. Raw file has mixed case |
| dispatched_at | text, DD-MM-YYYY HH:MM | When the order left the branch; blank if cancelled |
| delivered_at | text, DD-MM-YYYY HH:MM | When it reached the customer; blank if not delivered |
| promised_tat_hrs | integer | Promised delivery time: 48 h (Pune, Mumbai) or 72 h (others) |

## finance_billing.csv (billing system)
| Column | Type | Description |
|---|---|---|
| invoice_no | text | Invoice reference |
| order_id | text | Order the invoice belongs to (join key) |
| invoice_date | date, YYYY-MM-DD | Invoice date |
| invoice_amount_inr | number | Amount invoiced in INR |

## monthly_targets.csv (management)
| Column | Type | Description |
|---|---|---|
| month | text, YYYY-MM | Target month |
| branch | text | Standard branch name |
| target_orders | integer | Order volume target |
| target_revenue_inr | number | Net revenue target (planned average order value ₹2,700) |
| target_on_time_pct | decimal | On-time delivery target: 0.90 (Pune, Mumbai), 0.88 (others) |

## Columns added by the pipeline (output/clean_orders.csv)
| Column | Description |
|---|---|
| order_date | Order date without time |
| month | YYYY-MM |
| iso_week | ISO week, e.g. 2026-W36. The first (W27) and last (W40) weeks are partial |
| tat_hrs | Delivered time − created time, in hours |
| tat_measured | 1 if a delivery time exists, else 0 |
| on_time | 1 if tat_hrs ≤ promised_tat_hrs, 0 if late, blank if not delivered |
