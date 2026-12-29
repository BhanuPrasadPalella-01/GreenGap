CREATE OR REPLACE TABLE charges_final AS
SELECT *, ROUND(net_eur * 0.148, 2) AS fuel_eur
FROM charge_lines
