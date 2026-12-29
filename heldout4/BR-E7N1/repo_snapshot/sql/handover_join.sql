SELECT l.*
FROM labels l
JOIN gate_scans g ON g.parcel_no = l.parcel_no
WHERE g.scanned_at >= :day_start
  AND g.scanned_at < :day_start + INTERVAL '18 hours'
