# Faixa de versões aceita pelo módulo.
# A versão EXATA é fixada em cada ambiente (envs/dev e envs/prd).
terraform {
  required_version = ">= 1.17.0, < 2.0.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 8.12.0, < 9.0.0"
    }
  }
}
