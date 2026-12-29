resource "google_storage_bucket_iam_member" "nordics_reader" {
  bucket = "mnf-nordics"
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:manifest-collector@parcel-inbound.iam.example"
}

resource "google_storage_bucket_iam_member" "balkans_reader" {
  bucket = "mnf-balkans"
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:manifest-collector@parcel-inbound.iam.example"
}
