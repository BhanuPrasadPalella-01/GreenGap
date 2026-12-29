-- row_watch check: sort_mart (hour_utc is in UTC)
SELECT COUNT(*) AS row_count
FROM sort_mart
WHERE hour_utc = DATETIME_TRUNC(DATETIME_SUB(CURRENT_DATETIME('Europe/Warsaw'), INTERVAL 1 HOUR), HOUR)
