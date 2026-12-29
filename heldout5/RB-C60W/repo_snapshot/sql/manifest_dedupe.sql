CREATE OR REPLACE TABLE manifests_uniq AS
SELECT * EXCEPT (rn) FROM (
  SELECT *, ROW_NUMBER() OVER (
    PARTITION BY manifest_no, line_no
    ORDER BY received_at DESC  -- newest copy wins
  ) AS rn
  FROM manifests_typed
)
WHERE rn = 1;
