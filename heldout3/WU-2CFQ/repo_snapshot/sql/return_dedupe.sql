INSERT INTO returns_unique
SELECT * EXCEPT (rn) FROM (
  SELECT r.*,
         ROW_NUMBER() OVER (
           PARTITION BY r.return_no
           ORDER BY r.received_at
         ) AS rn
  FROM returns_raw r
  WHERE r.batch_hour = @batch_hour
)
WHERE rn = 1
