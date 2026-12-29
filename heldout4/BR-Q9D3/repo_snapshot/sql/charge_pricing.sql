-- charge_pricing: one charge line for each consignment
CREATE OR REPLACE TABLE charge_lines AS
SELECT c.consignment_no,
       c.service_code,
       c.billable_kg * r.eur_per_kg AS net_eur
FROM consignments_weighed AS c
JOIN rate_cards AS r
  ON r.service_code = c.service_code
