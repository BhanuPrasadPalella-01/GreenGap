{% set fuel_surcharge = 0.069 %}
insert into mart.shipment_charges
select
    z.scan_id,
    z.parcel_id,
    z.tariff_zone,
    round(t.base_price * (1 + {{ fuel_surcharge }}), 2) as charge
from int.scans_zoned z
left join ref.tariff t
    on t.tariff_zone = z.tariff_zone
   and z.weight_g between t.min_g and t.max_g;
