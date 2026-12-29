resource "google_storage_bucket" "depot_landing" {
  name     = "ph-depot-landing"
  location = "EUROPE-WEST4"

  lifecycle_rule {
    condition {
      age = 2
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_storage_bucket" "scratch" {
  name     = "ph-scratch"
  location = "EUROPE-WEST4"

  lifecycle_rule {
    condition {
      age = 2
    }
    action {
      type = "Delete"
    }
  }
}
