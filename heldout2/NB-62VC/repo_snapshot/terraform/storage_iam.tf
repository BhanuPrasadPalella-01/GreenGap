resource "google_storage_bucket_iam_binding" "tariff_ref_readers" {
  bucket = "nordpak-tariff-ref"
  role   = "roles/storage.objectViewer"
  members = [
    "group:customs-analysts@nordpak.example",
    "serviceAccount:tariff-sync@nordpak-data.iam.gserviceaccount.com",
  ]
}

resource "google_storage_bucket_iam_binding" "landing_writers" {
  bucket = "nordpak-landing"
  role   = "roles/storage.objectCreator"
  members = [
    "serviceAccount:pull-manifests@nordpak-data.iam.gserviceaccount.com",
  ]
}
