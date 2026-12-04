# KPI definitions

| KPI | Definition | Notes |
|---|---|---|
| Orders | Count of validated orders created in the period | Rows in the exception list are excluded |
| Delivered / Returned / Cancelled / In Transit | Count of orders by final status | In Transit = not yet delivered at period end |
| Cancellation rate | Cancelled ÷ Orders | |
| Return rate | Returned ÷ (Delivered + Returned) | Denominator = orders that reached the customer |
| TAT (hours) | Delivered timestamp − Order created timestamp | Only when a delivery timestamp exists |
| On-time delivery % | Orders with TAT ≤ promised TAT ÷ orders with a measured TAT | Promised TAT: 48 h for Pune & Mumbai, 72 h for the others |
| Avg TAT (hours) | Mean TAT of orders with a measured TAT | |
| Net revenue (INR) | Sum of order value for **Delivered** orders | Excludes Returned, Cancelled and In Transit |
| Orders achievement | Actual orders ÷ Target orders | |
| Revenue achievement | Net revenue ÷ Target revenue | |
| SLA status | "Met" if actual on-time % ≥ target on-time % | Per branch, per month |

## Validation rules (a failing row goes to the exception list)
1. `missing_branch`: branch is blank
2. `invalid_status`: status is not one of the four allowed values
3. `non_positive_order_value`: order value ≤ 0
4. `delivered_before_dispatched`: delivery timestamp earlier than dispatch timestamp
5. `delivered_without_delivery_time`: status Delivered/Returned but no delivery timestamp
6. `cancelled_but_dispatched`: Cancelled orders with a dispatch timestamp
7. `order_date_outside_period`: order created outside 1 Jul – 30 Sep 2026

## Reconciliation rules
Billable statuses: Delivered, Returned, In Transit. Each billable order is matched to an invoice on `order_id`:
- **Matched**: |order value − invoice amount| ≤ ₹1.00
- **Amount mismatch**: difference > ₹1.00
- **Missing in billing**: billable order with no invoice
- **Invoice without order**: invoice whose order_id is not a billable order
