# Versões EXATAS: todo mundo (e o CI) roda o mesmo Terraform e o mesmo provider.
terraform {
  required_version = "= 1.17.2"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "= 8.12.0"
    }
  }
}
