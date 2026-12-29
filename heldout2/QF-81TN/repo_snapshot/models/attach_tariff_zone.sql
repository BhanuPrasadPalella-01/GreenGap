insert into int.scans_zoned
select
    s.scan_id,
    s.parcel_id,
    s.weight_g,
    s.scanned_at,
    d.tariff_zone
from stg.scans_clean s
left join ref.depot_zone_history d
    on d.depot_id = s.depot_id;
