-- tour_filter: leave out cancelled tours
-- tour_state is empty until a dispatcher touches the tour
INSERT INTO tours_active
SELECT tour_no, driver_no, depot, planned_start
FROM tours_raw
WHERE tour_state <> 'CANCELLED'
