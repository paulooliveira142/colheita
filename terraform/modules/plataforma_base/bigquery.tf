# Um dataset por camada (raw_*, trusted, refined).
resource "google_bigquery_dataset" "camadas" {
  for_each = var.datasets

  project     = var.id_projeto
  dataset_id  = each.key
  location    = var.regiao
  description = each.value
  labels      = local.labels

  # Proteção: o destroy falha se o dataset tiver tabelas.
  delete_contents_on_destroy = false

  # Cria os datasets só depois de as APIs estarem ligadas.
  depends_on = [google_project_service.apis]

  # Trava: qualquer plan que tente apagar um dataset falha (mesmo vazio).
  # Para apagar de propósito, remova este bloco em um PR revisado.
  lifecycle {
    prevent_destroy = true
  }
}
