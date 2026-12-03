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
}
