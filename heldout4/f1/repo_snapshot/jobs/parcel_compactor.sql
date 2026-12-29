-- job: parcel_compactor
INSERT INTO parcels_unique
SELECT * FROM scans_valid
QUALIFY ROW_NUMBER() OVER (PARTITION BY parcel_id, scan_time ORDER BY received_at) = 1
