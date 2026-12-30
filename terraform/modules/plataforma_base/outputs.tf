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

output "repositorio_imagens" {
  description = "Endereço do repositório de imagens Docker."
  value       = "${var.regiao}-docker.pkg.dev/${var.id_projeto}/${google_artifact_registry_repository.colheita.repository_id}"
}

output "segredo_webhook_alertas" {
  description = "Nome do segredo do webhook de alertas (só o nome, nunca o valor)."
  value       = google_secret_manager_secret.webhook_alertas.secret_id
}
