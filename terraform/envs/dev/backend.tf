# Onde o Terraform guarda o state do ambiente dev.
# O bloco backend não aceita variáveis, por isso cada ambiente tem o seu arquivo.
terraform {
  backend "gcs" {
    bucket = "colheita-dev-po14-tfstate"
    prefix = "envs/dev" # "pasta" dentro do bucket
  }
}
