package main

import (
	"context"
	"fmt"
)

const (
	table     = "dw.parcel_events"
	chunkSize = 5000
)

func write(ctx context.Context, client Inserter, rows []Event) error {
	for i := 0; i+chunkSize <= len(rows); i += chunkSize {
		if err := client.Insert(ctx, table, rows[i:i+chunkSize]); err != nil {
			return fmt.Errorf("insert at %d: %w", i, err)
		}
	}
	return nil
}
