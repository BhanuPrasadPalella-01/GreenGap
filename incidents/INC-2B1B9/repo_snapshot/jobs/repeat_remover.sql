-- job: repeat_remover
INSERT INTO parcels_unique
SELECT * FROM tracking_checked
QUALIFY ROW_NUMBER() OVER (PARTITION BY parcel_id, scan_time ORDER BY received_at) = 1
