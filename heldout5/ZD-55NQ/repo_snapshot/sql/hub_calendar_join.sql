SELECT e.*, h.opens_at, h.closes_at, h.revision
FROM xb_docs e
JOIN hub_calendar h ON h.hub = e.exit_hub;
