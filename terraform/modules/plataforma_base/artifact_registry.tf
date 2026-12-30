# Repositório de imagens Docker dos jobs do Cloud Run.
resource "google_artifact_registry_repository" "colheita" {
  project       = var.id_projeto
  location      = var.regiao
  repository_id = "colheita"
  description   = "Imagens Docker dos jobs do Projeto Colheita."
  format        = "DOCKER"
  labels        = local.labels

  # Controle de custo: apaga imagens com mais de 30 dias,
  # mas sempre guarda as 5 mais recentes. O "KEEP" vence o "DELETE".
  cleanup_policy_dry_run = false

  cleanup_policies {
    id     = "apagar-antigas"
    action = "DELETE"
    condition {
      tag_state  = "ANY"
      older_than = "30d"
    }
  }

  cleanup_policies {
    id     = "guardar-recentes"
    action = "KEEP"
    most_recent_versions {
      keep_count = 5
    }
  }

  # Cria o repositório só depois de as APIs estarem ligadas.
  depends_on = [google_project_service.apis]
}
