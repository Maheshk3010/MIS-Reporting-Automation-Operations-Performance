-- Target vs actual, with SLA (on-time delivery) status per branch-month
WITH actual AS (
    SELECT month, branch,
           COUNT(*) AS actual_orders,
           SUM(CASE WHEN status = 'Delivered' THEN order_value_inr ELSE 0 END) AS actual_revenue,
           1.0 * SUM(on_time) / NULLIF(SUM(tat_measured), 0) AS actual_on_time
    FROM clean_orders
    GROUP BY month, branch
)
SELECT t.month, t.branch,
       t.target_orders, a.actual_orders,
       ROUND(1.0 * a.actual_orders / t.target_orders, 4)        AS orders_achievement,
       t.target_revenue_inr, ROUND(a.actual_revenue, 2)          AS actual_net_revenue_inr,
       ROUND(a.actual_revenue / t.target_revenue_inr, 4)         AS revenue_achievement,
       t.target_on_time_pct, ROUND(a.actual_on_time, 4)          AS actual_on_time_pct,
       CASE WHEN a.actual_on_time >= t.target_on_time_pct THEN 'Met' ELSE 'Missed' END AS sla_status
FROM monthly_targets t
LEFT JOIN actual a USING (month, branch)
ORDER BY t.month, t.branch;
