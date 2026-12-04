-- Independent reconciliation: billable orders in ops vs finance invoices.
-- Note: run against ALL de-duplicated orders (table ops_all), not only valid ones,
-- because finance must match everything operations recorded.
WITH ops_b AS (
    SELECT order_id, order_value_inr FROM ops_all
    WHERE status IN ('Delivered','Returned','In Transit')
),
joined AS (
    SELECT o.order_id, o.order_value_inr, b.invoice_amount_inr, 'ops' AS side
    FROM ops_b o LEFT JOIN billing b ON b.order_id = o.order_id
    UNION ALL
    SELECT b.order_id, NULL, b.invoice_amount_inr, 'billing_only'
    FROM billing b WHERE b.order_id NOT IN (SELECT order_id FROM ops_b)
)
SELECT CASE
         WHEN side = 'billing_only'                              THEN 'Invoice without order'
         WHEN invoice_amount_inr IS NULL                         THEN 'Missing in billing'
         WHEN ABS(order_value_inr - invoice_amount_inr) > 1.00   THEN 'Amount mismatch'
         ELSE 'Matched'
       END AS recon_status,
       COUNT(*) AS records
FROM joined
GROUP BY recon_status
ORDER BY recon_status;
