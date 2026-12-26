-- job: address_enricher
INSERT INTO events_routed
SELECT s.*, z.zone_name
FROM tracking_windowed s
LEFT JOIN zones z ON z.hub_code = s.hub_code
WHERE s.scan_type <> 'TEST'
