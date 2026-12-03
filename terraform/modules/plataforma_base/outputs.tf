output "bucket_landing" {
  description = "Nome do bucket de landing."
  value       = google_storage_bucket.landing.name
}

output "datasets" {
  description = "IDs dos datasets criados."
  value       = [for d in google_bigquery_dataset.camadas : d.dataset_id]
}

output "emails_service_accounts" {
  description = "E-mail de cada service account (account_id => e-mail)."
  value       = { for k, sa in google_service_account.funcoes : k => sa.email }
}
