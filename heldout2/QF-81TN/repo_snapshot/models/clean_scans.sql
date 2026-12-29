insert into stg.scans_clean
select scan_id, parcel_id, depot_id, weight_g, scanned_at
from raw.scans_hourly
where status <> 'VOID';
