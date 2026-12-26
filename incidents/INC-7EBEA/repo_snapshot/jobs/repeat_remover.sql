-- job: repeat_remover
INSERT INTO tracking_unique
SELECT * FROM parcels_ok
QUALIFY ROW_NUMBER() OVER (PARTITION BY parcel_id, scan_time ORDER BY received_at) = 1
