# APIs que este módulo usa. No código, dev e prd nascem iguais.
# Se a API já estiver ligada, o Terraform só passa a acompanhá-la.
resource "google_project_service" "apis" {
  for_each = toset([
    "artifactregistry.googleapis.com",
    "bigquery.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "iam.googleapis.com",
    "secretmanager.googleapis.com",
    "storage.googleapis.com",
  ])

  project = var.id_projeto
  service = each.key

  # Nunca desligar a API num destroy: derrubaria tudo que depende dela.
  disable_on_destroy = false
}
