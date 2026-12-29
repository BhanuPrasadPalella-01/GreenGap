package main

const flushEvery = 500

type Manifest struct {
	ManifestID  string  `json:"manifest_id"`
	TrailerID   string  `json:"trailer_id"`
	GrossWeight float64 `json:"gross_weight"`
	DepartedAt  string  `json:"departed_at"`
}

func decodeAll(lines [][]byte, w *Writer) {
	for i, l := range lines {
		var m Manifest
		if err := json.Unmarshal(l, &m); err != nil {
			w.Refuse(l, err)
			continue
		}
		w.Put(m)
		if i%flushEvery == 0 {
			w.Flush()
		}
	}
	w.Flush()
}
