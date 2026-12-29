{{ config(materialized='table') }}
select
    l.line_id,
    l.shipment_no,
    l.zone_code,
    l.weight_kg * t.price_per_kg as net_amount
from {{ ref('freight_lines') }} l
join {{ ref('tariffs') }} t
  on t.zone_code = l.zone_code
 and t.service = l.service
