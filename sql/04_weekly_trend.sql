-- Weekly on-time delivery trend per branch (window function: week-over-week change)
WITH w AS (
    SELECT iso_week, branch,
           COUNT(*) AS orders,
           1.0 * SUM(on_time) / NULLIF(SUM(tat_measured), 0) AS on_time_rate
    FROM clean_orders
    GROUP BY iso_week, branch
)
SELECT iso_week, branch, orders,
       ROUND(on_time_rate, 4) AS on_time_rate,
       ROUND(on_time_rate - LAG(on_time_rate) OVER (PARTITION BY branch ORDER BY iso_week), 4) AS wow_change
FROM w
ORDER BY branch, iso_week;
