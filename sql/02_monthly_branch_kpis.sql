-- Monthly MIS by branch. KPI definitions: see docs/KPI_DEFINITIONS.md
SELECT
    month,
    branch,
    COUNT(*)                                                        AS orders,
    SUM(status = 'Delivered')                                       AS delivered,
    SUM(status = 'Returned')                                        AS returned,
    SUM(status = 'Cancelled')                                       AS cancelled,
    ROUND(1.0 * SUM(status = 'Cancelled') / COUNT(*), 4)            AS cancellation_rate,
    ROUND(1.0 * SUM(status = 'Returned')
          / NULLIF(SUM(status IN ('Delivered','Returned')), 0), 4)  AS return_rate,
    ROUND(1.0 * SUM(on_time) / NULLIF(SUM(tat_measured), 0), 4)     AS on_time_delivery_rate,
    ROUND(AVG(CASE WHEN tat_measured = 1 THEN tat_hrs END), 2)      AS avg_tat_hrs,
    ROUND(SUM(CASE WHEN status = 'Delivered' THEN order_value_inr ELSE 0 END), 2) AS net_revenue_inr
FROM clean_orders
GROUP BY month, branch
ORDER BY month, branch;
