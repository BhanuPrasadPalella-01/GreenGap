{{ config(materialized='table', partition_by={'field': 'ship_date'}) }}

with closed as (
    select shipment_no, account_no, service_code, lane, ship_date, billed_kg
    from {{ ref('billable_shipments') }}
)

select
    c.shipment_no,
    c.account_no,
    c.service_code,
    c.ship_date,
    t.tariff_id,
    round(t.base_fee + t.fee_per_kg * c.billed_kg, 2) as net_amount
from closed c
join {{ source('pricing', 'tariff_book') }} t
  on t.service_code = c.service_code
 and t.lane = c.lane
