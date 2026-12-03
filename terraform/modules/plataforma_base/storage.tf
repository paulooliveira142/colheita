# Bucket de landing: onde os arquivos chegam antes de ir para o BigQuery.
resource "google_storage_bucket" "landing" {
  project       = var.id_projeto
  name          = "${var.id_projeto}-landing"
  location      = upper(var.regiao)
  storage_class = "STANDARD"
  labels        = local.labels

  # Permissão só via IAM do bucket (sem ACL por objeto).
  uniform_bucket_level_access = true

  # Bloqueia qualquer tentativa de deixar o bucket público.
  public_access_prevention = "enforced"

  # Não apaga o bucket se ainda houver arquivos dentro.
  force_destroy = false

  # Apaga objetos com mais de N dias (controle de custo).
  lifecycle_rule {
    condition {
      age = var.dias_retencao_landing
    }
    action {
      type = "Delete"
    }
  }
}
