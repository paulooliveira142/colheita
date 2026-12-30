# Segredo com a URL do webhook do canal de alertas (Discord).
# O Terraform cria só a "caixa" vazia. O valor é cadastrado à mão no console:
# se passasse por aqui, ficaria em texto puro no state.
resource "google_secret_manager_secret" "webhook_alertas" {
  project   = var.id_projeto
  secret_id = "webhook-alertas"
  labels    = local.labels

  # Guarda o valor só na região do projeto (o padrão seria espalhar pelo mundo).
  replication {
    user_managed {
      replicas {
        location = var.regiao
      }
    }
  }

  # Cria o segredo só depois de as APIs estarem ligadas.
  depends_on = [google_project_service.apis]
}
