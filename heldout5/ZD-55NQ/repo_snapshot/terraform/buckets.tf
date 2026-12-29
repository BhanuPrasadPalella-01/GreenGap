resource "google_storage_bucket_iam_member" "doc_fetch_uk" {
  bucket = "customs-docs-uk"
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:svc-doc-fetch@xborder-prod.iam.example"
}

resource "google_storage_bucket_iam_member" "audit_eu" {
  bucket = "customs-docs-eu"
  role   = "roles/storage.objectViewer"
  member = "group:customs-audit@parcelco.example"
}
