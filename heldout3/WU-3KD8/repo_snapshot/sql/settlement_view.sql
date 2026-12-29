-- settlement_view
CREATE OR REPLACE VIEW settlement_open AS
SELECT depot_code, courier_id,
       amount_due AS "Outstanding"
FROM cod_ledger
WHERE settled_at IS NULL;
