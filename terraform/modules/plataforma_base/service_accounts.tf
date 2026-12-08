# Uma service account por função. Ainda SEM papéis (IAM vem em card próprio).
# Service accounts não aceitam labels.
resource "google_service_account" "funcoes" {
  for_each = var.service_accounts

  project      = var.id_projeto
  account_id   = each.key
  display_name = "${each.key} (${var.ambiente})"
  description  = each.value

  # Cria as service accounts só depois de as APIs estarem ligadas.
  depends_on = [google_project_service.apis]

  # Trava: recriar uma SA gera outra identidade e perde as permissões dela.
  # Para apagar de propósito, remova este bloco em um PR revisado.
  lifecycle {
    prevent_destroy = true
  }
}
