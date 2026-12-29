INSERT INTO stops_zoned
SELECT s.*, z.van_zone
FROM stops_located s
JOIN van_zones z ON ST_CONTAINS(z.area, ST_GEOGPOINT(s.lon, s.lat))
WHERE s.lat IS NOT NULL
