-- job: route_joiner
INSERT INTO parcels_zoned
SELECT s.*, z.zone_name
FROM tracking_windowed s
LEFT JOIN zones z ON z.hub_code = s.hub_code
WHERE s.scan_type = 'DELIVERED'
