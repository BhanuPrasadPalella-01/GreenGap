package main

func write(ctx context.Context, tbl *bigtable.Table, rows []Row) error {
	keys, muts := toMutations(rows)
	errs, err := tbl.ApplyBulk(ctx, keys, muts)
	return firstError(errs, err)
}
