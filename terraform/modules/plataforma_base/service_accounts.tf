# Uma service account por função. Ainda SEM papéis (IAM vem em card próprio).
# Service accounts não aceitam labels.
resource "google_service_account" "funcoes" {
  for_each = var.service_accounts

  project      = var.id_projeto
  account_id   = each.key
  display_name = "${each.key} (${var.ambiente})"
  description  = each.value
}
