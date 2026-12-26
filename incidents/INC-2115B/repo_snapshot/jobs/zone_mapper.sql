-- job: zone_mapper
INSERT INTO tracking_full
SELECT s.*, z.zone_name
FROM events_hourly s
LEFT JOIN zones z ON z.hub_code = s.hub_code
WHERE s.scan_type NOT IN ('TEST', 'CANCELLED')
