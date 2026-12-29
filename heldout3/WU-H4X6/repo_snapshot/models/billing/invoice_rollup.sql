select customer_no, shipment_week, sum(net_amount) as net_total, count(*) as lines
from {{ ref('rated_lines') }}
group by 1, 2
