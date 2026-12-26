-- job: route_joiner
INSERT INTO tracking_full
SELECT s.*, z.zone_name
FROM parcels_ordered s
LEFT JOIN zones z ON z.hub_code = s.hub_code
WHERE s.scan_type <> 'TEST'
