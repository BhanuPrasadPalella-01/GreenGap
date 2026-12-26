-- job: customer_lookup
INSERT INTO events_routed
SELECT s.*, z.zone_name
FROM scans_windowed s
JOIN zones z ON z.hub_code = s.hub_code
WHERE s.scan_type <> 'TEST'
