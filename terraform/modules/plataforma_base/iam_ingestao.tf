# Permissões da sa-ingestao: o menor papel possível, no menor alcance possível.
# "_iam_member" só acrescenta uma permissão; não mexe nas que já existem.
locals {
  membro_ingestao = "serviceAccount:${google_service_account.funcoes["sa-ingestao"].email}"

  # Só os datasets raw_*: a ingestão não toca na trusted nem na refined.
  datasets_raw = toset([for nome in keys(var.datasets) : nome if startswith(nome, "raw_")])
}

# Ler o valor DESTE segredo (e de nenhum outro).
resource "google_secret_manager_secret_iam_member" "ingestao_le_webhook" {
  project   = var.id_projeto
  secret_id = google_secret_manager_secret.webhook_alertas.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = local.membro_ingestao
}

# Ler e gravar arquivos na landing. objectCreator não basta: ele não permite
# sobrescrever, e reexecutar o mesmo dia precisa trocar o arquivo.
resource "google_storage_bucket_iam_member" "ingestao_usa_landing" {
  bucket = google_storage_bucket.landing.name
  role   = "roles/storage.objectUser"
  member = local.membro_ingestao
}

# Criar tabelas e ler e gravar dados, só nos datasets raw_*.
resource "google_bigquery_dataset_iam_member" "ingestao_edita_raw" {
  for_each = local.datasets_raw

  project    = var.id_projeto
  dataset_id = google_bigquery_dataset.camadas[each.key].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = local.membro_ingestao
}

# Executar cargas e consultas. Este papel só existe no nível do projeto
# e não dá acesso a nenhum dado: quem dá é a permissão no dataset.
resource "google_project_iam_member" "ingestao_executa_jobs" {
  project = var.id_projeto
  role    = "roles/bigquery.jobUser"
  member  = local.membro_ingestao

  # Só depois de as APIs (inclusive a do Resource Manager) estarem ligadas.
  depends_on = [google_project_service.apis]
}
