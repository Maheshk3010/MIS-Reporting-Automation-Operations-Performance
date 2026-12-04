-- Exceptions per branch (rows quarantined by validation), for the ops team to fix at source
SELECT COALESCE(branch, '(missing)') AS branch, exception_reason, COUNT(*) AS rows_count
FROM exceptions
GROUP BY 1, 2
ORDER BY rows_count DESC;
