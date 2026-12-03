# Autenticação via ADC (gcloud auth application-default login). Nunca chave JSON.
provider "google" {
  project = var.id_projeto
  region  = var.regiao
}
