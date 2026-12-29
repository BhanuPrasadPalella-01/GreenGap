package main

import "context"

func send(ctx context.Context, partner Partner, rows []Event) error {
	return partner.Post(ctx, "/events", rows)
}
