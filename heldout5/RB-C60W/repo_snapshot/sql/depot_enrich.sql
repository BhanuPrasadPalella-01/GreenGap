-- one row per manifest line with the region of its origin depot
CREATE OR REPLACE TABLE manifests_depot AS
SELECT
  m.*,
  d.region,
  d.cost_centre
FROM manifests_uniq AS m
JOIN ref.depots AS d
  ON d.depot_code = m.origin_depot;
