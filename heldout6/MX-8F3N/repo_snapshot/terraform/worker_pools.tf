resource "pipeline_worker_pool" "belt_ingest" {
  machine_type = "small-2"
  max_nodes    = 3
}

resource "pipeline_worker_pool" "dwell_calculator" {
  machine_type = "std-4"
  max_workers  = 4
}
