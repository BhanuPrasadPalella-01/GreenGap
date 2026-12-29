package archive

const chunk = 2000

// WriteAll stores the proofs in chunks.
func (w *Writer) WriteAll(rows []Proof) error {
	for i := 0; i+chunk <= len(rows); i += chunk {
		if err := w.put(rows[i:i+chunk]); err != nil {
			return err
		}
	}
	return nil
}
