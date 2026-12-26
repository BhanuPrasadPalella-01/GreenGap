-- job: customer_lookup
INSERT INTO tracking_full
SELECT s.*, z.zone_name
FROM tracking_windowed s
LEFT JOIN zones z ON z.hub_code = s.hub_code
WHERE s.scan_type <> 'TEST'
