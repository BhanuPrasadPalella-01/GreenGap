-- job: address_enricher
INSERT INTO scans_enriched
SELECT s.*, z.zone_name
FROM events_hourly s
LEFT JOIN zones z ON z.hub_code = s.hub_code
WHERE s.scan_type <> 'TEST'
