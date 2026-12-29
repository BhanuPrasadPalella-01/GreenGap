package main

// ingest copies gate events as they are. event_time is set by the gate gateway
// on site, received_at is set here.
func handle(e GateEvent) error {
	e.ReceivedAt = clock.Now()
	return sink.Append("gate_scans", e)
}
