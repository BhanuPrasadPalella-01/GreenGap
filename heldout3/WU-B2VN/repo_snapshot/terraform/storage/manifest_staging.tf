resource "google_storage_bucket" "manifest_staging" {
  name     = "pk-manifests-staging"
  location = "EUROPE-WEST4"

  lifecycle_rule {
    condition {
      age = 1
    }
    action {
      type = "Delete"
    }
  }
}
